"""ORM model: the customers table described as a Python class.

Each attribute is one column. SQLAlchemy turns queries on this class into SQL,
so the endpoints never write SQL as text.
Keep this in sync with db/schema.sql, which the pipeline runs to create the table.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Identity, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# Length limits, shared with the request checks in app/schemas.py
NAME_MAX = 100
EMAIL_MAX = 254   # longest email address the email standard allows
PHONE_MAX = 20    # international numbers are at most 15 digits, plus "+" and spaces


class Customer(Base):
    __tablename__ = "customers"

    # Identity(always=True): the database generates the id (1, 2, 3...), we never send it
    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX), nullable=False)
    email: Mapped[str] = mapped_column(String(EMAIL_MAX), nullable=False, unique=True)
    phone: Mapped[str | None] = mapped_column(String(PHONE_MAX))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # onupdate: SQLAlchemy sets this to now() on every UPDATE it sends
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
