"""Customer endpoints.

Routes:
    POST  /customers                    add a customer (409 if the email is used)
    GET   /customers                    list active customers (paged: ?limit=50&offset=0)
    GET   /customers/search?name=...    active customers whose name contains the text
    GET   /customers/lookup?id=... or ?email=...   one customer by id or by email
    GET   /customers/{id}               one customer by id
    PATCH /customers/{id}               change only the fields that were sent
    POST  /customers/{id}/deactivate    soft delete (row is kept, marked inactive)
    POST  /customers/{id}/activate      undo a deactivate

Every route needs a store's API key (X-API-Key header, see app/auth.py) and only
ever sees that store's customers; another store's customer answers 404.

The single-customer reads return inactive customers too, so a deactivated
customer can be found and activated again. The list and the search show active only.
"""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_store
from app.cache import clear_report
from app.db import get_db
from app.models import Customer, Store
from app.schemas import CustomerCreate, CustomerOut, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["customers"])


def get_or_404(db: Session, customer_id: int, store: Store) -> Customer:
    """This store's customer with that id. 404 if unknown or owned by another store."""
    query = select(Customer).where(Customer.id == customer_id, Customer.store_id == store.id)
    customer = db.scalars(query).first()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


def commit_or_409(db: Session):
    """Save the changes. If the email is already used, undo and return 409.

    The unique (store_id, email) index in the database is what catches it, so two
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
def add_customer(body: CustomerCreate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """Add a customer to the caller's store. Returns 409 if the store already has that email."""
    customer = Customer(store_id=store.id, **body.model_dump())  # store from the key, never the body
    db.add(customer)
    commit_or_409(db)
    clear_report(store.id)
    db.refresh(customer)  # reload to get the id and dates the database filled in
    return customer


@router.get("", response_model=list[CustomerOut])
def list_customers(
    limit: int = Query(50, ge=1, le=200),   # page size: default 50, max 200 so paging can't be switched off
    offset: int = Query(0, ge=0),           # how many rows to skip: 0 = first page
    db: Session = Depends(get_db),
    store: Store = Depends(get_current_store),
):
    """This store's active customers, oldest first, one page at a time."""
    query = (
        select(Customer)
        .where(Customer.store_id == store.id, Customer.active.is_(True))
        .order_by(Customer.id)  # a fixed order, otherwise pages could overlap or miss rows
        .limit(limit)
        .offset(offset)
    )
    return db.scalars(query).all()


@router.get("/search", response_model=list[CustomerOut])
def search_by_name(
    name: str = Query(min_length=1),
    limit: int = Query(50, ge=1, le=200),   # page size: default 50, max 200 so paging can't be switched off
    offset: int = Query(0, ge=0),           # how many rows to skip: 0 = first page
    db: Session = Depends(get_db),
    store: Store = Depends(get_current_store),
):
    """Active customers whose name contains the text, ignoring case ("ahmed" finds "Ahmed Ali")."""
    query = (
        select(Customer)
        .where(
            Customer.store_id == store.id,
            Customer.active.is_(True),
            Customer.name.icontains(name, autoescape=True),
        )
        .order_by(Customer.id)
        .limit(limit)
        .offset(offset)
    )
    return db.scalars(query).all()


@router.get("/lookup", response_model=CustomerOut)
def lookup(
    id: int | None = None,
    email: str | None = None,
    db: Session = Depends(get_db),
    store: Store = Depends(get_current_store),
):
    """Find one customer by id or by email. Send exactly one of the two."""
    if (id is None) == (email is None):
        raise HTTPException(
            status_code=422, detail="Send either id or email, not both or neither"
        )
    if id is not None:
        return get_or_404(db, id, store)
    query = select(Customer).where(Customer.store_id == store.id, Customer.email == email)
    customer = db.scalars(query).first()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """One customer by id. 404 if unknown or another store's."""
    return get_or_404(db, customer_id, store)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int, body: CustomerUpdate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)
):
    """Change only the fields that were sent. 404 if unknown, 409 if the new email is taken."""
    customer = get_or_404(db, customer_id, store)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(customer, field, value)
    commit_or_409(db)
    clear_report(store.id)
    db.refresh(customer)
    return customer


def set_active(db: Session, customer_id: int, store: Store, active: bool) -> Customer:
    """Shared helper for activate and deactivate."""
    customer = get_or_404(db, customer_id, store)
    customer.active = active
    db.commit()
    db.refresh(customer)
    return customer


@router.post("/{customer_id}/deactivate", response_model=CustomerOut)
def deactivate_customer(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """Soft delete: mark the customer inactive. The row stays in the table."""
    return set_active(db, customer_id, store, False)


@router.post("/{customer_id}/activate", response_model=CustomerOut)
def activate_customer(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    """Undo a deactivate."""
    return set_active(db, customer_id, store, True)
