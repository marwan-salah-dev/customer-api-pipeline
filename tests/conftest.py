"""Shared test setup, run automatically by pytest before every test."""

import os

import pytest
from sqlalchemy import text

from app.db import get_engine


@pytest.fixture(autouse=True)
def clean_table():
    """Start every test with empty customers, orders and payments tables.

    Safety check: refuse to run unless DATABASE_URL points at a database whose
    name ends in _test, so the tests can never wipe a real database.
    """
    url = os.environ["DATABASE_URL"]
    assert url.endswith("_test"), "Tests must run against a database ending in _test"
    with get_engine().begin() as conn:
        # Emptied together because payments points at orders and orders at customers.
        # RESTART IDENTITY resets the id counters so every test starts from id 1.
        conn.execute(text("TRUNCATE payments, orders, customers RESTART IDENTITY"))
    yield
