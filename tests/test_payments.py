"""Tests for the payment endpoints: add (ORM), change (SQL UPDATE), remove (SQL DELETE)."""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-API-Key": "dubai-test-key"})   # Dubai's key, see conftest.py


def new_order():
    customer = client.post("/customers", json={"name": "Ali Hassan", "email": "ali@example.com"}).json()
    return client.post(f"/customers/{customer['id']}/orders", json={"product": "Pallet", "amount": 100}).json()


def pay(order_id, amount):
    return client.post(f"/orders/{order_id}/payments", json={"amount": amount})


def test_add_payment():
    order = new_order()
    response = pay(order["id"], "40.00")
    assert response.status_code == 201
    assert response.json()["order_id"] == order["id"]
    assert response.json()["amount"] == "40.00"


def test_payment_for_unknown_order_is_404():
    assert pay(999, 10).status_code == 404


def test_negative_payment_is_rejected():
    order = new_order()
    assert pay(order["id"], -5).status_code == 422


def test_zero_payment_is_rejected():
    order = new_order()
    assert pay(order["id"], 0).status_code == 422


def test_paying_exactly_what_is_left_is_allowed():
    order = new_order()   # 100
    pay(order["id"], 60)
    assert pay(order["id"], 40).status_code == 201


def test_paying_more_than_is_owed_is_409():
    order = new_order()   # 100
    pay(order["id"], 60)
    response = pay(order["id"], 50)
    assert response.status_code == 409
    assert "40" in response.json()["detail"]


def test_payment_through_db_function():
    order = new_order()   # 100
    response = client.post(f"/sql/orders/{order['id']}/payments", json={"amount": 60})
    assert response.status_code == 201
    assert response.json()["amount"] == "60.00"


def test_db_function_refuses_overpaying():
    order = new_order()   # 100
    pay(order["id"], 60)
    response = client.post(f"/sql/orders/{order['id']}/payments", json={"amount": 50})
    assert response.status_code == 409
    assert "40" in response.json()["detail"]


def test_db_function_unknown_order_is_404():
    assert client.post("/sql/orders/999/payments", json={"amount": 10}).status_code == 404


def test_update_payment():
    payment = pay(new_order()["id"], 40).json()
    response = client.patch(f"/payments/{payment['id']}", json={"amount": "55.50"})
    assert response.status_code == 200
    assert response.json()["amount"] == "55.50"


def test_update_unknown_payment_is_404():
    assert client.patch("/payments/999", json={"amount": 10}).status_code == 404


def test_delete_payment():
    payment = pay(new_order()["id"], 40).json()
    assert client.delete(f"/payments/{payment['id']}").status_code == 204
    assert client.delete(f"/payments/{payment['id']}").status_code == 404   # already gone
