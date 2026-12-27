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


@router.get("/balances", response_model=list[CustomerBalance])
def balances(db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """What each customer ordered, paid and still owes. Comes from the cache when there is a fresh copy."""
    report = get_report(store.id)
    if report is None:   # nothing saved, or too old: ask the database and save the answer
        report = [row._mapping for row in db.execute(text(BALANCES), {"store_id": store.id})]
        save_report(store.id, report)
    return report
