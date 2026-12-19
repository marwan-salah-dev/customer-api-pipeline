"""Payment endpoints. A payment pays (part of) one order.

Routes:
    POST   /orders/{id}/payments   add a payment to an order (404 if the order is unknown)
    PATCH  /payments/{id}          change a payment's amount  (plain SQL UPDATE)
    DELETE /payments/{id}          remove a payment           (plain SQL DELETE)
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Order, Payment
from app.schemas import PaymentCreate, PaymentOut

router = APIRouter(tags=["payments"])


@router.post("/orders/{order_id}/payments", status_code=201, response_model=PaymentOut)
def add_payment(order_id: int, body: PaymentCreate, db: Session = Depends(get_db)):
    """Add a payment to an order. 404 if the order doesn't exist, 409 if it would pay more than is owed."""
    # with_for_update locks the order row until commit, so two payments at the same time can't both pass the check
    order = db.get(Order, order_id, with_for_update=True)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.order_id == order_id))
    remaining = order.amount - paid
    if body.amount > remaining:
        raise HTTPException(status_code=409, detail=f"Payment is more than the {remaining} still owed on this order")
    payment = Payment(order_id=order_id, **body.model_dump())
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return payment


UPDATE_PAYMENT = """
    UPDATE payments
    SET amount = :amount
    WHERE id = :id
    RETURNING id, order_id, amount, paid_at
"""


@router.patch("/payments/{payment_id}", response_model=PaymentOut)
def update_payment(payment_id: int, body: PaymentCreate, db: Session = Depends(get_db)):
    """Change a payment's amount. 404 if the payment doesn't exist."""
    # :amount and :id are bound parameters: the values are sent separately, never pasted into the SQL
    row = db.execute(text(UPDATE_PAYMENT), {"amount": body.amount, "id": payment_id}).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    db.commit()
    return row._mapping


DELETE_PAYMENT = "DELETE FROM payments WHERE id = :id"


@router.delete("/payments/{payment_id}", status_code=204)
def delete_payment(payment_id: int, db: Session = Depends(get_db)):
    """Remove a payment. 404 if the payment doesn't exist."""
    result = db.execute(text(DELETE_PAYMENT), {"id": payment_id})
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Payment not found")
    db.commit()
    return Response(status_code=204)
