"""Tests for the balance report, and proof that the one-step join counts twice.

Data: Ali has 2 orders (100 and 50); the 100 order is paid in 2 parts (30 + 20).
Sara has 1 order (70), unpaid. Omar has no orders.
"""

import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import get_engine
from app.main import app
from app.reports import BALANCES_WRONG

client = TestClient(app, headers={"X-API-Key": "dubai-test-key"})   # Dubai's key, see conftest.py


@pytest.fixture(autouse=True)
def data():
    ids = {}
    for name in ["Ali", "Sara", "Omar"]:
        ids[name] = client.post("/customers", json={"name": name, "email": f"{name.lower()}@example.com"}).json()["id"]
    big = client.post(f"/customers/{ids['Ali']}/orders", json={"product": "Pallet", "amount": 100}).json()
    client.post(f"/customers/{ids['Ali']}/orders", json={"product": "Container", "amount": 50})
    client.post(f"/customers/{ids['Sara']}/orders", json={"product": "Pallet", "amount": 70})
    client.post(f"/orders/{big['id']}/payments", json={"amount": 30})
    client.post(f"/orders/{big['id']}/payments", json={"amount": 20})


def test_balances():
    rows = {row["name"]: row for row in client.get("/reports/balances").json()}
    assert rows["Ali"]["order_count"] == 2
    assert Decimal(rows["Ali"]["total_ordered"]) == 150
    assert Decimal(rows["Ali"]["total_paid"]) == 50
    assert Decimal(rows["Ali"]["balance"]) == 100
    assert Decimal(rows["Sara"]["balance"]) == 70
    assert rows["Omar"]["order_count"] == 0           # kept by the LEFT JOIN
    assert Decimal(rows["Omar"]["balance"]) == 0      # NULL turned into 0 by COALESCE


def test_one_step_join_counts_the_order_twice():
    with get_engine().connect() as conn:
        ali = conn.execute(text(BALANCES_WRONG)).mappings().first()
    # the 100 order has 2 payments, so it is counted twice: 3 orders and 250 instead of 2 and 150
    assert ali["order_count"] == 3
    assert ali["total_ordered"] == 250
