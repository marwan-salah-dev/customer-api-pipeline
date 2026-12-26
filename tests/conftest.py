"""Shared test setup, run automatically by pytest before every test."""

import os

import pytest
from sqlalchemy import text

from app.auth import hash_key
from app import cache, rate_limit
from app.db import get_engine

# Two test stores. The test files send DUBAI's key unless they test isolation.
DUBAI_KEY = "dubai-test-key"
RIYADH_KEY = "riyadh-test-key"


@pytest.fixture(autouse=True)
def clean_table():
    """Start every test with empty tables and two stores: Dubai (id 1) and Riyadh (id 2).

    Safety check: refuse to run unless DATABASE_URL points at a database whose
    name ends in _test, so the tests can never wipe a real database.
    """
    url = os.environ["DATABASE_URL"]
    assert url.endswith("_test"), "Tests must run against a database ending in _test"
    with get_engine().begin() as conn:
        # Emptied together because payments points at orders, orders at customers, customers at stores.
        # RESTART IDENTITY resets the id counters so every test starts from id 1.
        conn.execute(text("TRUNCATE payments, orders, customers, stores RESTART IDENTITY"))
        conn.execute(
            text("INSERT INTO stores (name, api_key_hash) VALUES ('Dubai', :dubai), ('Riyadh', :riyadh)"),
            {"dubai": hash_key(DUBAI_KEY), "riyadh": hash_key(RIYADH_KEY)},
        )
    rate_limit.counters.clear()   # every test starts with fresh rate-limit counters
    cache.reports.clear()         # and with no saved reports
    yield
