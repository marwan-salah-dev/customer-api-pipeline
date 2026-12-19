"""ORM model: the customers table described as a Python class.

Each attribute is one column. SQLAlchemy turns queries on this class into SQL,
so the endpoints never write SQL as text.
Keep this in sync with db/schema.sql, which the pipeline runs to create the table.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Identity, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# Length limits, shared with the request checks in app/schemas.py
NAME_MAX = 100
EMAIL_MAX = 254   # longest email address the email standard allows
PHONE_MAX = 20    # international numbers are at most 15 digits, plus "+" and spaces
PRODUCT_MAX = 100


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False, unique=True)
    # SHA-256 of the store's API key (64 hex characters); the key itself is never stored
    api_key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


class Customer(Base):
    __tablename__ = "customers"

    # Identity(always=True): the database generates the id (1, 2, 3...), we never send it
    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    # ForeignKey: the store that owns this customer; every query filters on it
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    email: Mapped[str] = mapped_column(String(EMAIL_MAX), nullable=False)  # unique per store, see schema.sql
    phone: Mapped[str | None] = mapped_column(String(PHONE_MAX))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # onupdate: SQLAlchemy sets this to now() on every UPDATE it sends
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    # One customer has many orders: customer.orders gives them as a list
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    # ForeignKey: must be an existing customers.id (REFERENCES in schema.sql)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    product: Mapped[str] = mapped_column(String(PRODUCT_MAX), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Each order has one customer: order.customer gives the Customer object
    customer: Mapped["Customer"] = relationship(back_populates="orders")
    # One order can be paid in parts: order.payments gives them as a list
    payments: Mapped[list["Payment"]] = relationship(back_populates="order")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    order: Mapped["Order"] = relationship(back_populates="payments")
