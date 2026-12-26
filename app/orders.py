"""Order endpoints. An order always belongs to one customer, so they sit under /customers/{id}.

Routes:
    POST /customers/{id}/orders   add an order for the customer (404 if the customer is unknown)
    GET  /customers/{id}/orders   the customer with all their orders, in one LEFT JOIN query
    POST /orders                  the same as the first route, with customer_id in the JSON body
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.auth import get_current_store
from app.cache import clear_report
from app.customers import get_or_404
from app.db import get_db
from app.models import Customer, Order, Store
from app.schemas import CustomerWithOrders, OrderCreate, OrderCreateWithCustomer, OrderOut

router = APIRouter(prefix="/customers/{customer_id}/orders", tags=["orders"])
body_router = APIRouter(prefix="/orders", tags=["orders"])   # same orders, customer_id in the body


@router.post("", status_code=201, response_model=OrderOut)
def add_order(
    customer_id: int, body: OrderCreate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)
):
    """Add an order for this customer. 404 if the customer doesn't exist or is another store's."""
    get_or_404(db, customer_id, store)  # clean 404 instead of a foreign key error (500)
    order = Order(customer_id=customer_id, **body.model_dump())
    db.add(order)
    db.commit()
    clear_report(store.id)
    db.refresh(order)  # reload to get the id and created_at the database filled in
    return order


@router.get("", response_model=CustomerWithOrders)
def customer_with_orders(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """The customer and all their orders, oldest order first. 404 if unknown."""
    # LEFT JOIN, not INNER: a customer with no orders still comes back, with orders = []
    # contains_eager: fill customer.orders from this join's rows, so no second query runs
    query = (
        select(Customer)
        .outerjoin(Customer.orders)
        .options(contains_eager(Customer.orders))
        .where(Customer.id == customer_id, Customer.store_id == store.id)
        .order_by(Order.id)
    )
    # unique(): the join gives one row per order, all for the same customer; this merges them into one
    customer = db.scalars(query).unique().first()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@body_router.post("", status_code=201, response_model=OrderOut)
def add_order_from_body(
    body: OrderCreateWithCustomer, db: Session = Depends(get_db), store: Store = Depends(get_current_store)
):
    """Add an order, with customer_id in the JSON body. 404 if the customer isn't this store's."""
    get_or_404(db, body.customer_id, store)  # same store check as the URL version
    order = Order(**body.model_dump())
    db.add(order)
    db.commit()
    clear_report(store.id)
    db.refresh(order)
    return order
