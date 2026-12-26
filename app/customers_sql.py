"""The customer endpoints again, written with plain SQL text instead of the ORM.

Same routes, same request and response shapes and same status codes as app/customers.py,
under /sql/customers instead of /customers. tests/test_customers.py runs every test
against both versions.

Every value goes in as a bound parameter (:name), never pasted into the SQL string,
so a value like "'; DROP TABLE customers; --" is only ever treated as text.

Every query also has store_id = :store_id, with the store taken from the API key (app/auth.py).
"""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_store
from app.cache import clear_report
from app.db import get_db
from app.models import Store
from app.schemas import CustomerCreate, CustomerOut, CustomerUpdate

router = APIRouter(prefix="/sql/customers", tags=["customers (SQL version)"])

COLUMNS = "id, name, email, phone, active, created_at, updated_at"


def run_or_409(db: Session, sql: str, params: dict):
    """Run an INSERT or UPDATE and return its row. 409 if the email is already used."""
    try:
        row = db.execute(text(sql), params).first()
    except IntegrityError as error:
        db.rollback()
        if isinstance(error.orig, psycopg.errors.UniqueViolation):
            raise HTTPException(status_code=409, detail="Email already exists")
        raise
    db.commit()
    return row


def one_or_404(row):
    if row is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return row._mapping


@router.post("", status_code=201, response_model=CustomerOut)
def add_customer(body: CustomerCreate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    sql = f"""
        INSERT INTO customers (store_id, name, email, phone)
        VALUES (:store_id, :name, :email, :phone)
        RETURNING {COLUMNS}
    """
    row = run_or_409(db, sql, {**body.model_dump(), "store_id": store.id})
    clear_report(store.id)
    return row._mapping


@router.get("", response_model=list[CustomerOut])
def list_customers(
    limit: int = Query(50, ge=1, le=200),   # page size: default 50, max 200 so paging can't be switched off
    offset: int = Query(0, ge=0),           # how many rows to skip: 0 = first page
    db: Session = Depends(get_db),
    store: Store = Depends(get_current_store),
):
    sql = f"""
        SELECT {COLUMNS} FROM customers WHERE store_id = :store_id AND active = true
        ORDER BY id
        LIMIT :limit OFFSET :offset
    """
    params = {"store_id": store.id, "limit": limit, "offset": offset}
    return [row._mapping for row in db.execute(text(sql), params)]


@router.get("/search", response_model=list[CustomerOut])
def search_by_name(
    name: str = Query(min_length=1),
    limit: int = Query(50, ge=1, le=200),   # page size: default 50, max 200 so paging can't be switched off
    offset: int = Query(0, ge=0),           # how many rows to skip: 0 = first page
    db: Session = Depends(get_db),
    store: Store = Depends(get_current_store),
):
    # Same as autoescape in the ORM version: a % or _ typed by the user is searched for
    # literally. / is the escape character, so it is escaped first.
    escaped = name.replace("/", "//").replace("%", "/%").replace("_", "/_")
    sql = f"""
        SELECT {COLUMNS} FROM customers
        WHERE store_id = :store_id AND active = true AND name ILIKE '%' || :name || '%' ESCAPE '/'
        ORDER BY id
        LIMIT :limit OFFSET :offset
    """
    params = {"name": escaped, "store_id": store.id, "limit": limit, "offset": offset}
    return [row._mapping for row in db.execute(text(sql), params)]


@router.get("/lookup", response_model=CustomerOut)
def lookup(
    id: int | None = None,
    email: str | None = None,
    db: Session = Depends(get_db),
    store: Store = Depends(get_current_store),
):
    if (id is None) == (email is None):
        raise HTTPException(status_code=422, detail="Send either id or email, not both or neither")
    if id is not None:
        sql, params = f"SELECT {COLUMNS} FROM customers WHERE id = :id AND store_id = :store_id", {"id": id}
    else:
        sql, params = f"SELECT {COLUMNS} FROM customers WHERE email = :email AND store_id = :store_id", {"email": email}
    return one_or_404(db.execute(text(sql), {**params, "store_id": store.id}).first())


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    sql = f"SELECT {COLUMNS} FROM customers WHERE id = :id AND store_id = :store_id"
    return one_or_404(db.execute(text(sql), {"id": customer_id, "store_id": store.id}).first())


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int, body: CustomerUpdate, db: Session = Depends(get_db), store: Store = Depends(get_current_store)
):
    changes = body.model_dump(exclude_unset=True)
    # The column names come from CustomerUpdate's fields (name, email, phone), never from
    # the caller, so building the SET list from them is safe. The values stay bound parameters.
    set_list = ", ".join(f"{field} = :{field}" for field in changes)
    if set_list:
        set_list += ", "
    sql = f"""
        UPDATE customers
        SET {set_list}updated_at = now()
        WHERE id = :id AND store_id = :store_id
        RETURNING {COLUMNS}
    """
    row = run_or_409(db, sql, {**changes, "id": customer_id, "store_id": store.id})
    clear_report(store.id)
    return one_or_404(row)


def set_active(db: Session, customer_id: int, store: Store, active: bool):
    sql = f"""
        UPDATE customers
        SET active = :active, updated_at = now()
        WHERE id = :id AND store_id = :store_id
        RETURNING {COLUMNS}
    """
    params = {"active": active, "id": customer_id, "store_id": store.id}
    row = db.execute(text(sql), params).first()
    db.commit()
    return one_or_404(row)


@router.post("/{customer_id}/deactivate", response_model=CustomerOut)
def deactivate_customer(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    return set_active(db, customer_id, store, False)


@router.post("/{customer_id}/activate", response_model=CustomerOut)
def activate_customer(customer_id: int, db: Session = Depends(get_db), store: Store = Depends(get_current_store)):
    return set_active(db, customer_id, store, True)
