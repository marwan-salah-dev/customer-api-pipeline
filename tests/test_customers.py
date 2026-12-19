"""Tests for the customer endpoints, including the error cases
(409 duplicate email, 404 unknown id, 422 bad body or bad query).

Every test runs twice: against the ORM version (/customers) and the plain SQL
version (/sql/customers). Each test starts with an empty table (see conftest.py).
"""

import sys

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-API-Key": "dubai-test-key"})   # Dubai's key, see conftest.py


class PrefixedClient:
    """Sends every request with a prefix in front of the path ("/sql" + "/customers")."""

    def __init__(self, prefix):
        self.prefix = prefix

    def get(self, path, **kwargs):
        return client.get(self.prefix + path, **kwargs)

    def post(self, path, **kwargs):
        return client.post(self.prefix + path, **kwargs)

    def patch(self, path, **kwargs):
        return client.patch(self.prefix + path, **kwargs)


@pytest.fixture(autouse=True, params=["", "/sql"], ids=["orm", "sql"])
def version(request, monkeypatch):
    # Swap this module's `api` for the chosen version; the tests below call api.get(...) etc.
    monkeypatch.setattr(sys.modules[__name__], "api", PrefixedClient(request.param))


api = PrefixedClient("")


def add(name, email, phone=None):
    return api.post("/customers", json={"name": name, "email": email, "phone": phone}).json()


# Add

def test_add_customer():
    response = api.post(
        "/customers",
        json={"name": "Ali Hassan", "email": "ali@example.com", "phone": "555-0101"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Ali Hassan"
    assert body["email"] == "ali@example.com"
    assert body["active"] is True


def test_duplicate_email_is_rejected():
    customer = {"name": "Ali Hassan", "email": "ali@example.com"}
    api.post("/customers", json=customer)
    response = api.post("/customers", json=customer)
    assert response.status_code == 409


def test_missing_name_is_rejected():
    response = api.post("/customers", json={"email": "ali@example.com"})
    assert response.status_code == 422


def test_too_long_values_are_rejected():
    assert api.post("/customers", json={"name": "a" * 101, "email": "a@b.com"}).status_code == 422
    assert api.post("/customers", json={"name": "Ali", "email": "a@b.com", "phone": "1" * 21}).status_code == 422


# Reads

def test_list_customers():
    add("Ali Hassan", "ali@example.com")
    response = api.get("/customers")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["email"] == "ali@example.com"


def add_five():
    for i in range(1, 6):
        add(f"Customer {i}", f"c{i}@example.com")


def test_list_is_paged():
    add_five()
    page1 = api.get("/customers", params={"limit": 2}).json()
    page2 = api.get("/customers", params={"limit": 2, "offset": 2}).json()
    last = api.get("/customers", params={"limit": 2, "offset": 4}).json()
    assert [c["id"] for c in page1] == [1, 2]
    assert [c["id"] for c in page2] == [3, 4]
    assert [c["id"] for c in last] == [5]
    assert api.get("/customers", params={"limit": 2, "offset": 6}).json() == []   # past the end


def test_default_page_size_is_50():
    for i in range(55):
        add(f"Customer {i}", f"c{i}@example.com")
    assert len(api.get("/customers").json()) == 50


def test_page_size_has_a_maximum():
    assert api.get("/customers", params={"limit": 500}).status_code == 422
    assert api.get("/customers", params={"limit": 0}).status_code == 422
    assert api.get("/customers", params={"offset": -1}).status_code == 422


def test_search_is_paged():
    add_five()
    rows = api.get("/customers/search", params={"name": "customer", "limit": 2, "offset": 2}).json()
    assert [c["id"] for c in rows] == [3, 4]


def test_get_by_id():
    ali = add("Ali Hassan", "ali@example.com")
    response = api.get(f"/customers/{ali['id']}")
    assert response.status_code == 200
    assert response.json()["email"] == "ali@example.com"


def test_get_by_id_unknown_returns_404():
    assert api.get("/customers/999").status_code == 404


def test_lookup_by_id_or_email():
    ali = add("Ali Hassan", "ali@example.com")
    assert api.get(f"/customers/lookup?id={ali['id']}").json()["email"] == "ali@example.com"
    assert api.get("/customers/lookup?email=ali@example.com").json()["id"] == ali["id"]


def test_lookup_needs_exactly_one_of_id_or_email():
    assert api.get("/customers/lookup").status_code == 422
    assert api.get("/customers/lookup?id=1&email=ali@example.com").status_code == 422


def test_lookup_unknown_email_returns_404():
    assert api.get("/customers/lookup?email=nobody@example.com").status_code == 404


def test_search_by_part_of_name():
    add("Ahmed Ali", "a1@example.com")
    add("Mohamed Ahmed", "a2@example.com")
    add("Sara Khalid", "s@example.com")
    response = api.get("/customers/search?name=ahmed")
    assert response.status_code == 200
    assert [c["name"] for c in response.json()] == ["Ahmed Ali", "Mohamed Ahmed"]


def test_search_treats_percent_as_text():
    add("Ahmed Ali", "a1@example.com")
    assert api.get("/customers/search?name=%25").json() == []


def test_search_hides_inactive():
    ahmed = add("Ahmed Ali", "a1@example.com")
    api.post(f"/customers/{ahmed['id']}/deactivate")
    assert api.get("/customers/search?name=ahmed").json() == []


# Deactivate and activate

def test_deactivate_hides_customer_from_list():
    ali = add("Ali Hassan", "ali@example.com")
    add("Mara", "mara@example.com")

    response = api.post(f"/customers/{ali['id']}/deactivate")
    assert response.status_code == 200
    assert response.json()["active"] is False

    listed = api.get("/customers").json()
    assert len(listed) == 1
    assert listed[0]["email"] == "mara@example.com"


def test_deactivated_customer_can_still_be_fetched_by_id():
    ali = add("Ali Hassan", "ali@example.com")
    api.post(f"/customers/{ali['id']}/deactivate")
    assert api.get(f"/customers/{ali['id']}").json()["active"] is False


def test_activate_brings_customer_back():
    ali = add("Ali Hassan", "ali@example.com")
    api.post(f"/customers/{ali['id']}/deactivate")

    response = api.post(f"/customers/{ali['id']}/activate")
    assert response.json()["active"] is True
    assert len(api.get("/customers").json()) == 1


def test_deactivate_unknown_customer_returns_404():
    assert api.post("/customers/999/deactivate").status_code == 404


# Partial update

def test_update_only_the_name():
    ali = add("Ali Hassan", "ali@example.com", "555-0101")
    response = api.patch(f"/customers/{ali['id']}", json={"name": "Ali H."})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Ali H."
    assert body["email"] == "ali@example.com"  # not sent, so unchanged
    assert body["phone"] == "555-0101"         # not sent, so unchanged


def test_update_can_clear_phone():
    ali = add("Ali Hassan", "ali@example.com", "555-0101")
    response = api.patch(f"/customers/{ali['id']}", json={"phone": None})
    assert response.json()["phone"] is None


def test_update_cannot_clear_name():
    ali = add("Ali Hassan", "ali@example.com")
    assert api.patch(f"/customers/{ali['id']}", json={"name": None}).status_code == 422


def test_update_to_taken_email_is_rejected():
    ali = add("Ali Hassan", "ali@example.com")
    add("Mara", "mara@example.com")
    response = api.patch(f"/customers/{ali['id']}", json={"email": "mara@example.com"})
    assert response.status_code == 409


def test_update_unknown_customer_returns_404():
    assert api.patch("/customers/999", json={"name": "X"}).status_code == 404
