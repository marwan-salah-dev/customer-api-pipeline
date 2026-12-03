"""Customer endpoints.

Routes:
    POST  /customers                    add a customer (409 if the email is used)
    GET   /customers                    list active customers
    GET   /customers/search?name=...    active customers whose name contains the text
    GET   /customers/lookup?id=... or ?email=...   one customer by id or by email
    GET   /customers/{id}               one customer by id
    PATCH /customers/{id}               change only the fields that were sent
    POST  /customers/{id}/deactivate    soft delete (row is kept, marked inactive)
    POST  /customers/{id}/activate      undo a deactivate

The single-customer reads return inactive customers too, so a deactivated
customer can be found and activated again. The list and the search show active only.
"""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Customer
from app.schemas import CustomerCreate, CustomerOut, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["customers"])


def get_or_404(db: Session, customer_id: int) -> Customer:
    customer = db.get(Customer, customer_id)  # looks the row up by primary key
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


def commit_or_409(db: Session):
    """Save the changes. If the email is already used, undo and return 409.

    The UNIQUE constraint on email in the database is what catches it, so two
    requests at the same moment still cannot create a duplicate.
    """
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if isinstance(error.orig, psycopg.errors.UniqueViolation):
            raise HTTPException(status_code=409, detail="Email already exists")
        raise


@router.post("", status_code=201, response_model=CustomerOut)
def add_customer(body: CustomerCreate, db: Session = Depends(get_db)):
    """Add a customer. Returns 409 if the email is already used."""
    customer = Customer(**body.model_dump())
    db.add(customer)
    commit_or_409(db)
    db.refresh(customer)  # reload to get the id and dates the database filled in
    return customer


@router.get("", response_model=list[CustomerOut])
def list_customers(db: Session = Depends(get_db)):
    """List active customers, oldest first."""
    query = select(Customer).where(Customer.active.is_(True)).order_by(Customer.id)
    return db.scalars(query).all()


@router.get("/search", response_model=list[CustomerOut])
def search_by_name(name: str = Query(min_length=1), db: Session = Depends(get_db)):
    """Active customers whose name contains the text, ignoring case ("ahmed" finds "Ahmed Ali")."""
    # autoescape: a % or _ typed by the user is searched for literally, not used as a wildcard
    query = (
        select(Customer)
        .where(Customer.active.is_(True), Customer.name.icontains(name, autoescape=True))
        .order_by(Customer.id)
    )
    return db.scalars(query).all()


@router.get("/lookup", response_model=CustomerOut)
def lookup(id: int | None = None, email: str | None = None, db: Session = Depends(get_db)):
    """Find one customer by id or by email. Send exactly one of the two."""
    if (id is None) == (email is None):
        raise HTTPException(status_code=422, detail="Send either id or email, not both or neither")
    if id is not None:
        return get_or_404(db, id)
    customer = db.scalars(select(Customer).where(Customer.email == email)).first()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    """One customer by id. 404 if unknown."""
    return get_or_404(db, customer_id)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, body: CustomerUpdate, db: Session = Depends(get_db)):
    """Change only the fields that were sent. 404 if unknown, 409 if the new email is taken."""
    customer = get_or_404(db, customer_id)
    # exclude_unset: only the fields the caller actually sent, so the UPDATE
    # SQLAlchemy builds only touches those columns
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(customer, field, value)
    commit_or_409(db)
    db.refresh(customer)
    return customer


def set_active(db: Session, customer_id: int, active: bool) -> Customer:
    """Shared helper for activate and deactivate."""
    customer = get_or_404(db, customer_id)
    customer.active = active
    db.commit()
    db.refresh(customer)
    return customer


@router.post("/{customer_id}/deactivate", response_model=CustomerOut)
def deactivate_customer(customer_id: int, db: Session = Depends(get_db)):
    """Soft delete: mark the customer inactive. The row stays in the table."""
    return set_active(db, customer_id, False)


@router.post("/{customer_id}/activate", response_model=CustomerOut)
def activate_customer(customer_id: int, db: Session = Depends(get_db)):
    """Undo a deactivate."""
    return set_active(db, customer_id, True)
