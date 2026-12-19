"""Tests for the order endpoints: add an order, and get a customer with their orders
(including a customer with no orders, which only works because the join is a LEFT JOIN).
"""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-API-Key": "dubai-test-key"})   # Dubai's key, see conftest.py


def add_customer(name, email):
    return client.post("/customers", json={"name": name, "email": email}).json()


def add_order(customer_id, product, amount):
    return client.post(f"/customers/{customer_id}/orders", json={"product": product, "amount": amount})


# Add

def test_add_order():
    ali = add_customer("Ali Hassan", "ali@example.com")
    response = add_order(ali["id"], "Pallet", "100.50")
    assert response.status_code == 201
    body = response.json()
    assert body["customer_id"] == ali["id"]
    assert body["product"] == "Pallet"
    assert body["amount"] == "100.50"   # Decimal comes back as a string so no cents are lost


def test_order_for_unknown_customer_is_404():
    assert add_order(999, "Pallet", 10).status_code == 404


def test_zero_amount_is_rejected():
    ali = add_customer("Ali Hassan", "ali@example.com")
    assert add_order(ali["id"], "Pallet", 0).status_code == 422


def test_empty_product_is_rejected():
    ali = add_customer("Ali Hassan", "ali@example.com")
    assert add_order(ali["id"], "", 10).status_code == 422


# Customer with orders

def test_customer_with_orders():
    ali = add_customer("Ali Hassan", "ali@example.com")
    add_order(ali["id"], "Pallet", 100)
    add_order(ali["id"], "Container", 50)
    response = client.get(f"/customers/{ali['id']}/orders")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Ali Hassan"
    assert [order["product"] for order in body["orders"]] == ["Pallet", "Container"]


def test_customer_without_orders_gets_empty_list():
    sara = add_customer("Sara Omar", "sara@example.com")
    response = client.get(f"/customers/{sara['id']}/orders")
    assert response.status_code == 200
    assert response.json()["orders"] == []


def test_orders_of_unknown_customer_is_404():
    assert client.get("/customers/999/orders").status_code == 404


def test_orders_are_not_mixed_between_customers():
    ali = add_customer("Ali Hassan", "ali@example.com")
    sara = add_customer("Sara Omar", "sara@example.com")
    add_order(ali["id"], "Pallet", 100)
    add_order(sara["id"], "Container", 50)
    orders = client.get(f"/customers/{sara['id']}/orders").json()["orders"]
    assert [order["product"] for order in orders] == ["Container"]


# customer_id in the body (POST /orders)

def test_add_order_with_customer_in_body():
    customer = add_customer("Ali Hassan", "ali@example.com")
    response = client.post("/orders", json={"customer_id": customer["id"], "product": "Pallet", "amount": 100})
    assert response.status_code == 201
    assert response.json()["customer_id"] == customer["id"]


def test_order_in_body_needs_customer_id():
    assert client.post("/orders", json={"product": "Pallet", "amount": 100}).status_code == 422


def test_order_in_body_for_unknown_customer_is_404():
    assert client.post("/orders", json={"customer_id": 999, "product": "Pallet", "amount": 100}).status_code == 404
