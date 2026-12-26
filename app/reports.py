"""Reports that join all three tables: customers, orders and payments.

Routes:
    GET /reports/balances   per customer: number of orders, total ordered, total paid, still owed
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_current_store
from app.cache import get_report, save_report
from app.db import get_db
from app.models import Store
from app.schemas import CustomerBalance

router = APIRouter(prefix="/reports", tags=["reports"])


# The balance query itself lives in the database as the view customer_balances (db/schema.sql),
# so the API, Power BI or any other app all read the same numbers. Here we only pick this store's rows.
BALANCES = """
    SELECT customer_id, name, order_count, total_ordered, total_paid, balance
    FROM customer_balances
    WHERE store_id = :store_id
    ORDER BY customer_id
"""

# The bad join, kept only to show the mistake (tests/test_reports.py runs it).
# Joining orders and payments in one go gives one row per payment, so an order
# with 2 payments appears twice and its amount is added twice (fan-out).
BALANCES_WRONG = """
    SELECT customers.id AS customer_id,
           customers.name,
           COUNT(orders.id) AS order_count,
           COALESCE(SUM(orders.amount), 0) AS total_ordered,
           COALESCE(SUM(payments.amount), 0) AS total_paid
    FROM customers
    LEFT JOIN orders ON orders.customer_id = customers.id
    LEFT JOIN payments ON payments.order_id = orders.id
    GROUP BY customers.id, customers.name
    ORDER BY customers.id
"""


@router.get("/balances", response_model=list[CustomerBalance])
def balances(db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """What each customer ordered, paid and still owes. Comes from the cache when there is a fresh copy."""
    report = get_report(store.id)
    if report is None:   # nothing saved, or too old: ask the database and save the answer
        report = [row._mapping for row in db.execute(text(BALANCES), {"store_id": store.id})]
        save_report(store.id, report)
    return report
