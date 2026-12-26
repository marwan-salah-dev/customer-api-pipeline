"""The report cache: used while it is fresh, dropped after a change, separate per store."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import cache
from app.db import get_engine
from app.main import app

dubai = TestClient(app, headers={"X-API-Key": "dubai-test-key"})
riyadh = TestClient(app, headers={"X-API-Key": "riyadh-test-key"})


def report(client=dubai):
    return client.get("/reports/balances").json()


@pytest.fixture(autouse=True)
def data():
    """Dubai has Ali (id 1) with one order of 100 (id 1) and one payment of 10 (id 1). The report is already cached."""
    dubai.post("/customers", json={"name": "Ali", "email": "ali@example.com"})
    dubai.post("/customers/1/orders", json={"product": "Pallet", "amount": 100})
    dubai.post("/orders/1/payments", json={"amount": 10})
    report()


def change_behind_the_api():
    """Change the database directly, so the API can't know its saved report is now wrong."""
    with get_engine().begin() as conn:
        conn.execute(text("UPDATE payments SET amount = 99"))


def test_second_request_comes_from_the_cache():
    change_behind_the_api()
    assert Decimal(report()[0]["total_paid"]) == 10   # still the saved report


def test_old_report_is_not_used(monkeypatch):
    change_behind_the_api()
    monkeypatch.setattr(cache, "CACHE_SECONDS", 0)   # everything saved is now too old
    assert Decimal(report()[0]["total_paid"]) == 99


@pytest.mark.parametrize("method, url, body", [
    ("POST", "/customers", {"name": "Sara", "email": "sara@example.com"}),
    ("PATCH", "/customers/1", {"name": "Ali Hassan"}),
    ("POST", "/sql/customers", {"name": "Sara", "email": "sara@example.com"}),
    ("PATCH", "/sql/customers/1", {"name": "Ali Hassan"}),
    ("POST", "/customers/1/orders", {"product": "Pallet", "amount": 50}),
    ("POST", "/orders", {"customer_id": 1, "product": "Pallet", "amount": 50}),
    ("POST", "/orders/1/payments", {"amount": 20}),
    ("POST", "/sql/orders/1/payments", {"amount": 20}),
    ("PATCH", "/payments/1", {"amount": 30}),
    ("DELETE", "/payments/1", None),
])
def test_every_change_clears_the_report(method, url, body):
    before = report()
    assert dubai.request(method, url, json=body).status_code < 300
    assert report() != before


def test_stores_do_not_share_a_report():
    assert len(report()) == 1
    assert report(riyadh) == []
