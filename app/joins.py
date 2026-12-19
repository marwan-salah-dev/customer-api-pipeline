"""One example of each join type between customers and orders, written two ways.

Routes:
    GET /joins/{kind}?version=orm   the join built with the SQLAlchemy ORM
    GET /joins/{kind}?version=sql   the same join written as plain SQL text
kind is one of: inner, left, right, full.
Only the caller's store's customers and orders are used (WHERE customers.store_id = the key's store).

Both versions of a kind return the same rows; tests/test_joins.py checks that.
With this schema RIGHT gives the same rows as INNER, and FULL the same as LEFT:
customer_id is NOT NULL with a foreign key, so an order without a customer can't exist.
"""

from enum import Enum

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.auth import get_current_store
from app.db import get_db
from app.models import Customer, Order, Store

router = APIRouter(prefix="/joins", tags=["joins"])


class JoinKind(str, Enum):
    inner = "inner"
    left = "left"
    right = "right"
    full = "full"


class Version(str, Enum):
    orm = "orm"
    sql = "sql"


COLUMNS = "customers.name AS customer, orders.product, orders.amount"
# Every order has a customer here, so filtering on the customer's store also keeps out other stores' orders
WHERE = "WHERE customers.store_id = :store_id"
ORDER = "ORDER BY customers.id, orders.id"

SQL = {
    # only customers that have orders, and only orders that have a customer
    JoinKind.inner: f"SELECT {COLUMNS} FROM customers INNER JOIN orders ON orders.customer_id = customers.id {WHERE} {ORDER}",
    # every customer; product and amount are NULL for a customer with no orders
    JoinKind.left: f"SELECT {COLUMNS} FROM customers LEFT JOIN orders ON orders.customer_id = customers.id {WHERE} {ORDER}",
    # every order; customer would be NULL for an order with no customer
    JoinKind.right: f"SELECT {COLUMNS} FROM customers RIGHT JOIN orders ON orders.customer_id = customers.id {WHERE} {ORDER}",
    # every customer and every order, matched where possible
    JoinKind.full: f"SELECT {COLUMNS} FROM customers FULL JOIN orders ON orders.customer_id = customers.id {WHERE} {ORDER}",
}


def orm_query(kind: JoinKind, store_id: int):
    query = select(Customer.name.label("customer"), Order.product, Order.amount)
    if kind == JoinKind.inner:
        query = query.join(Order, Order.customer_id == Customer.id)
    elif kind == JoinKind.left:
        query = query.outerjoin(Order, Order.customer_id == Customer.id)
    elif kind == JoinKind.right:
        # SQLAlchemy has no right join: start from orders and LEFT JOIN customers instead
        query = query.select_from(Order).outerjoin(Customer, Order.customer_id == Customer.id)
    else:
        query = query.outerjoin(Order, Order.customer_id == Customer.id, full=True)
    return query.where(Customer.store_id == store_id).order_by(Customer.id, Order.id)


@router.get("/{kind}")
def join_example(
    kind: JoinKind, version: Version = Version.orm, db: Session = Depends(get_db), store: Store = Depends(get_current_store)
):
    """Rows of the chosen join, as {customer, product, amount}."""
    if version == Version.sql:
        rows = db.execute(text(SQL[kind]), {"store_id": store.id})
    else:
        rows = db.execute(orm_query(kind, store.id))
    return [dict(row._mapping) for row in rows]
