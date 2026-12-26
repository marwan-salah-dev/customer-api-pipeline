"""Payment endpoints. A payment pays (part of) one order.

Routes:
    POST   /orders/{id}/payments   add a payment to an order (404 if the order is unknown)
    POST   /sql/orders/{id}/payments   the same, with the checks inside the database function add_payment
    PATCH  /payments/{id}          change a payment's amount  (plain SQL UPDATE)
    DELETE /payments/{id}          remove a payment           (plain SQL DELETE)

Payments have no store_id: a payment belongs to an order, the order to a customer, and the
customer to a store. So every route checks that chain ends at the caller's store; otherwise 404.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth import get_current_store
from app.cache import clear_report
from app.db import get_db
from app.models import Customer, Order, Payment, Store
from app.schemas import PaymentCreate, PaymentOut

router = APIRouter(tags=["payments"])


def get_order_or_404(db: Session, order_id: int, store: Store) -> Order:
    """This store's order, locked until commit. 404 if unknown or another store's."""
    query = (
        select(Order)
        .join(Customer, Customer.id == Order.customer_id)  # the order's store is its customer's store
        .where(Order.id == order_id, Customer.store_id == store.id)
        # locks the order row until commit, so two payments at the same time can't both pass the check
        .with_for_update(of=Order)
    )
    order = db.scalars(query).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.post("/orders/{order_id}/payments", status_code=201, response_model=PaymentOut)
def add_payment(order_id: int, body: PaymentCreate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """Add a payment to an order. 404 if the order doesn't exist or is another store's, 409 if it would pay more than is owed."""
    order = get_order_or_404(db, order_id, store)
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.order_id == order_id))
    remaining = order.amount - paid
    if body.amount > remaining:
        raise HTTPException(status_code=409, detail=f"Payment is more than the {remaining} still owed on this order")
    payment = Payment(order_id=order_id, **body.model_dump())
    db.add(payment)
    db.commit()
    clear_report(store.id)
    db.refresh(payment)
    return payment


@router.post("/sql/orders/{order_id}/payments", status_code=201, response_model=PaymentOut)
def add_payment_in_db(
    order_id: int, body: PaymentCreate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)
):
    """Same rules as add_payment, but they run inside the database function add_payment (db/schema.sql)."""
    params = {"store_id": store.id, "order_id": order_id, "amount": body.amount}
    try:
        row = db.execute(text("SELECT * FROM add_payment(:store_id, :order_id, :amount)"), params).first()
    except DBAPIError as error:
        db.rollback()
        # the function signals what went wrong with an error code (SQLSTATE)
        code = getattr(error.orig, "sqlstate", None)
        if code == "P0002":
            raise HTTPException(status_code=404, detail="Order not found")
        if code == "23514":
            raise HTTPException(status_code=409, detail=error.orig.diag.message_primary)
        raise
    db.commit()
    clear_report(store.id)
    return row._mapping


# FROM in an UPDATE (USING in a DELETE) brings in orders and customers so the WHERE can walk
# payment -> order -> customer -> store. Another store's payment matches no row.
UPDATE_PAYMENT = """
    UPDATE payments
    SET amount = :amount
    FROM orders, customers
    WHERE payments.id = :id
      AND orders.id = payments.order_id
      AND customers.id = orders.customer_id
      AND customers.store_id = :store_id
    RETURNING payments.id, payments.order_id, payments.amount, payments.paid_at
"""


@router.patch("/payments/{payment_id}", response_model=PaymentOut)
def update_payment(payment_id: int, body: PaymentCreate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """Change a payment's amount. 404 if the payment doesn't exist or is another store's."""
    # :amount and :id are bound parameters: the values are sent separately, never pasted into the SQL
    row = db.execute(text(UPDATE_PAYMENT), {"amount": body.amount, "id": payment_id, "store_id": store.id}).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    db.commit()
    clear_report(store.id)
    return row._mapping


DELETE_PAYMENT = """
    DELETE FROM payments
    USING orders, customers
    WHERE payments.id = :id
      AND orders.id = payments.order_id
      AND customers.id = orders.customer_id
      AND customers.store_id = :store_id
"""


@router.delete("/payments/{payment_id}", status_code=204)
def delete_payment(payment_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """Remove a payment. 404 if the payment doesn't exist or is another store's."""
    result = db.execute(text(DELETE_PAYMENT), {"id": payment_id, "store_id": store.id})
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Payment not found")
    db.commit()
    clear_report(store.id)
    return Response(status_code=204)
