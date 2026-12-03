"""Request and response shapes (the API contract).

FastAPI checks every request against these and returns 422 by itself if a field
is missing, has the wrong type or is too long, so bad data never reaches the database.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import EMAIL_MAX, NAME_MAX, PHONE_MAX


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
