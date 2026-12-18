"""The customer endpoints again, written with plain SQL text instead of the ORM.

Same routes, same request and response shapes and same status codes as app/customers.py,
under /sql/customers instead of /customers. tests/test_customers.py runs every test
against both versions.

Every value goes in as a bound parameter (:name), never pasted into the SQL string,
so a value like "'; DROP TABLE customers; --" is only ever treated as text.
"""

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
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
def add_customer(body: CustomerCreate, db: Session = Depends(get_db)):
    sql = f"""
        INSERT INTO customers (name, email, phone)
        VALUES (:name, :email, :phone)
        RETURNING {COLUMNS}
    """
    return run_or_409(db, sql, body.model_dump())._mapping


@router.get("", response_model=list[CustomerOut])
def list_customers(db: Session = Depends(get_db)):
    sql = f"SELECT {COLUMNS} FROM customers WHERE active = true ORDER BY id"
    return [row._mapping for row in db.execute(text(sql))]


@router.get("/search", response_model=list[CustomerOut])
def search_by_name(name: str = Query(min_length=1), db: Session = Depends(get_db)):
    # Same as autoescape in the ORM version: a % or _ typed by the user is searched for
    # literally. / is the escape character, so it is escaped first.
    escaped = name.replace("/", "//").replace("%", "/%").replace("_", "/_")
    sql = f"""
        SELECT {COLUMNS} FROM customers
        WHERE active = true AND name ILIKE '%' || :name || '%' ESCAPE '/'
        ORDER BY id
    """
    return [row._mapping for row in db.execute(text(sql), {"name": escaped})]


@router.get("/lookup", response_model=CustomerOut)
def lookup(id: int | None = None, email: str | None = None, db: Session = Depends(get_db)):
    if (id is None) == (email is None):
        raise HTTPException(status_code=422, detail="Send either id or email, not both or neither")
    if id is not None:
        sql, params = f"SELECT {COLUMNS} FROM customers WHERE id = :id", {"id": id}
    else:
        sql, params = f"SELECT {COLUMNS} FROM customers WHERE email = :email", {"email": email}
    return one_or_404(db.execute(text(sql), params).first())


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, db: Session = Depends(get_db)):
    sql = f"SELECT {COLUMNS} FROM customers WHERE id = :id"
    return one_or_404(db.execute(text(sql), {"id": customer_id}).first())


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, body: CustomerUpdate, db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True)
    # The column names come from CustomerUpdate's fields (name, email, phone), never from
    # the caller, so building the SET list from them is safe. The values stay bound parameters.
    set_list = ", ".join(f"{field} = :{field}" for field in changes)
    if set_list:
        set_list += ", "
    sql = f"""
        UPDATE customers
        SET {set_list}updated_at = now()
        WHERE id = :id
        RETURNING {COLUMNS}
    """
    return one_or_404(run_or_409(db, sql, {**changes, "id": customer_id}))


def set_active(db: Session, customer_id: int, active: bool):
    sql = f"""
        UPDATE customers
        SET active = :active, updated_at = now()
        WHERE id = :id
        RETURNING {COLUMNS}
    """
    row = db.execute(text(sql), {"active": active, "id": customer_id}).first()
    db.commit()
    return one_or_404(row)


@router.post("/{customer_id}/deactivate", response_model=CustomerOut)
def deactivate_customer(customer_id: int, db: Session = Depends(get_db)):
    return set_active(db, customer_id, False)


@router.post("/{customer_id}/activate", response_model=CustomerOut)
def activate_customer(customer_id: int, db: Session = Depends(get_db)):
    return set_active(db, customer_id, True)
