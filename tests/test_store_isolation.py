"""Store isolation: one API and one database, but each store only ever sees its own data.

Dubai (store 1) adds a customer, an order and a payment. Riyadh (store 2) then tries to
read, change and use them, and must get 404 every time, as if they didn't exist.
"""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.main import app

dubai = TestClient(app, headers={"X-API-Key": "dubai-test-key"})
riyadh = TestClient(app, headers={"X-API-Key": "riyadh-test-key"})
nobody = TestClient(app)


@pytest.fixture
def dubai_data():
    customer = dubai.post("/customers", json={"name": "Ali Hassan", "email": "ali@example.com"}).json()
    order = dubai.post(f"/customers/{customer['id']}/orders", json={"product": "Pallet", "amount": 100}).json()
    payment = dubai.post(f"/orders/{order['id']}/payments", json={"amount": 40}).json()
    return customer, order, payment


# Check 1: who are you?

def test_no_key_is_401():
    assert nobody.get("/customers").status_code == 401


def test_wrong_key_is_401():
    assert nobody.get("/customers", headers={"X-API-Key": "made-up"}).status_code == 401


def test_health_needs_no_key():
    # Azure's health check calls /health without a key
    assert nobody.get("/health").status_code == 200


# Check 2: what can you see?

@pytest.mark.parametrize("prefix", ["", "/sql"], ids=["orm", "sql"])
def test_other_store_cannot_see_or_change_customer(dubai_data, prefix):
    customer, _, _ = dubai_data
    cid = customer["id"]
    assert riyadh.get(f"{prefix}/customers").json() == []
    assert riyadh.get(f"{prefix}/customers/{cid}").status_code == 404
    assert riyadh.get(f"{prefix}/customers/lookup", params={"email": "ali@example.com"}).status_code == 404
    assert riyadh.get(f"{prefix}/customers/search", params={"name": "ali"}).json() == []
    assert riyadh.patch(f"{prefix}/customers/{cid}", json={"name": "Hacked"}).status_code == 404
    assert riyadh.post(f"{prefix}/customers/{cid}/deactivate").status_code == 404
    # and Dubai still sees it, unchanged
    assert dubai.get(f"{prefix}/customers/{cid}").json()["name"] == "Ali Hassan"


def test_other_store_cannot_see_or_add_orders(dubai_data):
    customer, _, _ = dubai_data
    assert riyadh.get(f"/customers/{customer['id']}/orders").status_code == 404
    response = riyadh.post(f"/customers/{customer['id']}/orders", json={"product": "Box", "amount": 10})
    assert response.status_code == 404
    body = {"customer_id": customer["id"], "product": "Box", "amount": 10}
    assert riyadh.post("/orders", json=body).status_code == 404


def test_other_store_cannot_touch_payments(dubai_data):
    _, order, payment = dubai_data
    assert riyadh.post(f"/orders/{order['id']}/payments", json={"amount": 10}).status_code == 404
    assert riyadh.post(f"/sql/orders/{order['id']}/payments", json={"amount": 10}).status_code == 404
    assert riyadh.patch(f"/payments/{payment['id']}", json={"amount": 1}).status_code == 404
    assert riyadh.delete(f"/payments/{payment['id']}").status_code == 404
    # Dubai's payment is still there with its amount
    assert dubai.patch(f"/payments/{payment['id']}", json={"amount": 40}).status_code == 200


def test_reports_and_joins_show_only_own_store(dubai_data):
    assert riyadh.get("/reports/balances").json() == []
    assert riyadh.get("/joins/left").json() == []
    rows = dubai.get("/reports/balances").json()
    assert [row["name"] for row in rows] == ["Ali Hassan"]
    assert Decimal(rows[0]["balance"]) == 60


def test_store_comes_from_the_key_not_the_body():
    # a store_id in the body is ignored; the customer lands in the caller's store
    riyadh.post("/customers", json={"name": "Sneaky", "email": "s@example.com", "store_id": 1})
    assert dubai.get("/customers").json() == []
    assert [c["name"] for c in riyadh.get("/customers").json()] == ["Sneaky"]


def test_same_email_allowed_in_two_stores_but_not_twice_in_one():
    body = {"name": "Ali", "email": "ali@example.com"}
    assert dubai.post("/customers", json=body).status_code == 201
    assert riyadh.post("/customers", json=body).status_code == 201   # different store: fine
    assert dubai.post("/customers", json=body).status_code == 409    # same store twice: refused
