"""One example of each join type between customers and orders, written two ways.

Routes:
    GET /joins/{kind}?version=orm   the join built with the SQLAlchemy ORM
    GET /joins/{kind}?version=sql   the same join written as plain SQL text
kind is one of: inner, left, right, full, cross.

Both versions of a kind return the same rows; tests/test_joins.py checks that.
With this schema RIGHT gives the same rows as INNER, and FULL the same as LEFT:
customer_id is NOT NULL with a foreign key, so an order without a customer can't exist.
"""

from enum import Enum

from fastapi import APIRouter, Depends
from sqlalchemy import select, text, true
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Customer, Order

router = APIRouter(prefix="/joins", tags=["joins"])


class JoinKind(str, Enum):
    inner = "inner"
    left = "left"
    right = "right"
    full = "full"
    cross = "cross"


class Version(str, Enum):
    orm = "orm"
    sql = "sql"


COLUMNS = "customers.name AS customer, orders.product, orders.amount"
ORDER = "ORDER BY customers.id, orders.id"

SQL = {
    # only customers that have orders, and only orders that have a customer
    JoinKind.inner: f"SELECT {COLUMNS} FROM customers INNER JOIN orders ON orders.customer_id = customers.id {ORDER}",
    # every customer; product and amount are NULL for a customer with no orders
    JoinKind.left: f"SELECT {COLUMNS} FROM customers RIGHT JOIN orders ON orders.customer_id = customers.id {ORDER}",
    # every order; customer would be NULL for an order with no customer
    JoinKind.right: f"SELECT {COLUMNS} FROM customers RIGHT JOIN orders ON orders.customer_id = customers.id {ORDER}",
    # every customer and every order, matched where possible
    JoinKind.full: f"SELECT {COLUMNS} FROM customers FULL JOIN orders ON orders.customer_id = customers.id {ORDER}",
    # every customer paired with every order, no ON condition (rows = customers x orders)
    JoinKind.cross: f"SELECT {COLUMNS} FROM customers CROSS JOIN orders {ORDER}",
}


def orm_query(kind: JoinKind):
    query = select(Customer.name.label("customer"), Order.product, Order.amount)
    if kind == JoinKind.inner:
        query = query.join(Order, Order.customer_id == Customer.id)
    elif kind == JoinKind.left:
        query = query.outerjoin(Order, Order.customer_id == Customer.id)
    elif kind == JoinKind.right:
        # SQLAlchemy has no right join: start from orders and LEFT JOIN customers instead
        query = query.select_from(Order).outerjoin(Customer, Order.customer_id == Customer.id)
    elif kind == JoinKind.full:
        query = query.outerjoin(Order, Order.customer_id == Customer.id, full=True)
    else:
        # join on "true" matches every pair, which is what CROSS JOIN does
        query = query.join(Order, true())
    return query.order_by(Customer.id, Order.id)


@router.get("/{kind}")
def join_example(kind: JoinKind, version: Version = Version.orm, db: Session = Depends(get_db)):
    """Rows of the chosen join, as {customer, product, amount}."""
    if version == Version.sql:
        rows = db.execute(text(SQL[kind]))
    else:
        rows = db.execute(orm_query(kind))
    return [dict(row._mapping) for row in rows]
