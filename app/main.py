"""Customer API: creates the app and wires the pieces together.

    app/main.py       the app, the root address and /health
    app/auth.py       who is calling: X-API-Key header -> store (401 if missing or unknown)
    app/customers.py  the customer endpoints (ORM version)
    app/customers_sql.py  the same endpoints written as plain SQL, under /sql/customers
    app/orders.py     the order endpoints (an order belongs to a customer)
    app/joins.py      one example of each join type, in the ORM and in plain SQL
    app/payments.py   the payment endpoints (a payment pays part of an order)
    app/reports.py    the balance report that joins customers, orders and payments
    app/cache.py      keeps the balance report in memory for a short time
    app/schemas.py    request and response shapes (what callers send and get back)
    app/models.py     the customers, orders and payments tables as ORM classes
    app/db.py         the database connection (engine and sessions)

It is the sample application delivered by the CI/CD pipeline in .github/workflows/ci.yml.
"""

import asyncio

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.customers import router as customers_router
from app.customers_sql import router as customers_sql_router
from app.joins import router as joins_router
from app.orders import body_router as orders_body_router
from app.orders import router as orders_router
from app.payments import router as payments_router
from app.reports import router as reports_router
from app.db import get_db

app = FastAPI(title="Customer API")

# How many requests may run at once. 15 = the most database connections SQLAlchemy opens by default (5 + 10 extra).
MAX_ACTIVE_REQUESTS = 15
slots = asyncio.Semaphore(MAX_ACTIVE_REQUESTS)


@app.middleware("http")
async def wait_for_a_slot(request: Request, call_next):
    """Queue the 16th request until one of the 15 running ones finishes.

    Without this, 100 users at once got stuck: some requests held every connection while
    waiting for a thread, and the others held every thread while waiting for a connection.
    """
    async with slots:
        return await call_next(request)


app.include_router(customers_router)
app.include_router(customers_sql_router)
app.include_router(orders_router)
app.include_router(orders_body_router)
app.include_router(joins_router)
app.include_router(payments_router)
app.include_router(reports_router)


@app.get("/", include_in_schema=False)
def root():
    """Opening the API's address goes straight to the documentation page."""
    return RedirectResponse(url="/docs")


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Return 200 if the app is running and can reach its database, else 503.

    The pipeline calls this after every deploy, so a deploy only counts as
    successful when the app actually works, not just when the files arrived.
    """
    try:
        db.execute(text("SELECT 1"))  # cheapest query: proves the database answers
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok"}
