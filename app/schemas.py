"""Request and response shapes (the API contract).

FastAPI checks every request against these and returns 422 by itself if a field
is missing, has the wrong type or is too long, so bad data never reaches the database.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import EMAIL_MAX, NAME_MAX, PHONE_MAX, PRODUCT_MAX


class CustomerCreate(BaseModel):
    """Body for POST /customers. Name and email are required, phone is optional."""

    name: str = Field(min_length=1, max_length=NAME_MAX)
    email: str = Field(min_length=3, max_length=EMAIL_MAX)
    phone: str | None = Field(default=None, max_length=PHONE_MAX)


class CustomerUpdate(BaseModel):
    """Body for PATCH /customers/{id}. Every field is optional: send only what changes."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX)
    email: str | None = Field(default=None, min_length=3, max_length=EMAIL_MAX)
    phone: str | None = Field(default=None, max_length=PHONE_MAX)

    @model_validator(mode="after")
    def name_and_email_cannot_be_cleared(self):
        # Leaving a field out means "don't change it". Sending null for name or
        # email would mean "empty it", which the table doesn't allow.
        for field in ("name", "email"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class CustomerOut(BaseModel):
    """What the API sends back for a customer."""

    model_config = ConfigDict(from_attributes=True)  # lets it read a Customer ORM object

    id: int
    name: str
    email: str
    phone: str | None
    active: bool
    created_at: datetime
    updated_at: datetime


class OrderCreate(BaseModel):
    """Body for POST /customers/{id}/orders. The customer comes from the URL, not the body."""

    product: str = Field(min_length=1, max_length=PRODUCT_MAX)
    # gt=0 is the same rule as CHECK (amount > 0); max_digits and decimal_places match NUMERIC(10, 2)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class OrderCreateWithCustomer(OrderCreate):
    """Body for POST /orders: the same fields, plus the customer in the body instead of the URL."""

    customer_id: int


class OrderOut(BaseModel):
    """What the API sends back for an order."""

    model_config = ConfigDict(from_attributes=True)  # lets it read an Order ORM object

    id: int
    customer_id: int
    product: str
    amount: Decimal
    created_at: datetime


class CustomerWithOrders(CustomerOut):
    """A customer with all their orders (GET /customers/{id}/orders)."""

    orders: list[OrderOut]


class PaymentCreate(BaseModel):
    """Body for POST /orders/{id}/payments and PATCH /payments/{id}."""

    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class PaymentOut(BaseModel):
    """What the API sends back for a payment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    amount: Decimal
    paid_at: datetime


class CustomerBalance(BaseModel):
    """One row of GET /reports/balances: what a customer ordered, paid and still owes."""

    customer_id: int
    name: str
    order_count: int
    total_ordered: Decimal
    total_paid: Decimal
    balance: Decimal
