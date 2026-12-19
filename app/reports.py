"""Reports that join all three tables: customers, orders and payments.

Routes:
    GET /reports/balances   per customer: number of orders, total ordered, total paid, still owed
"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_current_store
from app.db import get_db
from app.models import Store
from app.schemas import CustomerBalance

router = APIRouter(prefix="/reports", tags=["reports"])


# Orders and payments are added up separately first (the two WITH parts), then each
# total is joined to customers. Each part has at most one row per customer, so
# nothing can be counted twice. LEFT JOIN keeps customers with no orders or payments,
# and COALESCE turns their NULL totals into 0.
BALANCES = """
    WITH order_totals AS (
        SELECT orders.customer_id, COUNT(*) AS order_count, SUM(orders.amount) AS total_ordered
        FROM orders
        GROUP BY orders.customer_id
    ),
    payment_totals AS (
        SELECT orders.customer_id, SUM(payments.amount) AS total_paid
        FROM payments
        INNER JOIN orders ON orders.id = payments.order_id
        GROUP BY orders.customer_id
    )
    SELECT customers.id AS customer_id,
           customers.name,
           COALESCE(order_totals.order_count, 0) AS order_count,
           COALESCE(order_totals.total_ordered, 0) AS total_ordered,
           COALESCE(payment_totals.total_paid, 0) AS total_paid,
           COALESCE(order_totals.total_ordered, 0) - COALESCE(payment_totals.total_paid, 0) AS balance
    FROM customers
    LEFT JOIN order_totals ON order_totals.customer_id = customers.id
    LEFT JOIN payment_totals ON payment_totals.customer_id = customers.id
    WHERE customers.store_id = :store_id
    ORDER BY customers.id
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
    """What each customer ordered, paid and still owes."""
    return [row._mapping for row in db.execute(text(BALANCES), {"store_id": store.id})]
