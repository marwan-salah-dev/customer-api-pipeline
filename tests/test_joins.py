"""Tests for the join examples. Data: Ali has 2 orders, Sara has 1, Omar has none.

Each join type is checked for the rows it should return, and the ORM version
is checked against the plain SQL version.
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

KINDS = ["inner", "left", "right", "full", "cross"]


@pytest.fixture(autouse=True)
def data():
    ids = {}
    for name in ["Ali", "Sara", "Omar"]:
        ids[name] = client.post("/customers", json={"name": name, "email": f"{name.lower()}@example.com"}).json()["id"]
    client.post(f"/customers/{ids['Ali']}/orders", json={"product": "Pallet", "amount": 100})
    client.post(f"/customers/{ids['Ali']}/orders", json={"product": "Container", "amount": 50})
    client.post(f"/customers/{ids['Sara']}/orders", json={"product": "Pallet", "amount": 70})


def pairs(kind, version="orm"):
    rows = client.get(f"/joins/{kind}", params={"version": version}).json()
    return [(row["customer"], row["product"]) for row in rows]


def test_inner_leaves_out_customer_without_orders():
    assert pairs("inner") == [("Ali", "Pallet"), ("Ali", "Container"), ("Sara", "Pallet")]


def test_left_keeps_customer_without_orders():
    assert pairs("left") == [("Ali", "Pallet"), ("Ali", "Container"), ("Sara", "Pallet"), ("Omar", None)]


def test_right_and_full_match_inner_and_left_here():
    # an order can't exist without a customer (NOT NULL foreign key)
    assert pairs("right") == pairs("inner")
    assert pairs("full") == pairs("left")


def test_cross_pairs_every_customer_with_every_order():
    assert len(pairs("cross")) == 3 * 3


@pytest.mark.parametrize("kind", KINDS)
def test_orm_and_sql_give_the_same_rows(kind):
    assert pairs(kind, "orm") == pairs(kind, "sql")


def test_unknown_kind_is_rejected():
    assert client.get("/joins/sideways").status_code == 422
