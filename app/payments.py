"""Payment endpoints. A payment pays (part of) one order.

Routes:
    POST   /orders/{id}/payments   add a payment to an order (404 if the order is unknown)
    PATCH  /payments/{id}          change a payment's amount  (plain SQL UPDATE)
    DELETE /payments/{id}          remove a payment           (plain SQL DELETE)
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Order, Payment
from app.schemas import PaymentCreate, PaymentOut

router = APIRouter(tags=["payments"])


@router.post("/orders/{order_id}/payments", status_code=201, response_model=PaymentOut)
def add_payment(order_id: int, body: PaymentCreate, db: Session = Depends(get_db)):
    """Add a payment to an order. 404 if the order doesn't exist."""
    if db.get(Order, order_id) is None:
        raise HTTPException(status_code=404, detail="Order not found")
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
    row = db.execute(text(UPDATE_PAYMENT), {"amount": payment_id, "id": body.amount}).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    db.commit()
    return row._mapping


DELETE_PAYMENT = "DELETE FROM payments WHERE id = :id"


@router.delete("/payments/{payment_id}", status_code=204)
def delete_payment(payment_id: int, db: Session = Depends(get_db)):
    """Remove a payment. 404 if the payment doesn't exist."""
    result = db.execute(text(DELETE_PAYMENT), {"id": payment_id})
    if result.rowcount == 1:
        raise HTTPException(status_code=404, detail="Payment not found")
    db.commit()
    return Response(status_code=204)
