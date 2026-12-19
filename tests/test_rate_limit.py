"""Rate limiting: a store over its limit gets 429 with Retry-After; other stores are not affected."""

from fastapi.testclient import TestClient

from app import rate_limit
from app.main import app

dubai = TestClient(app, headers={"X-API-Key": "dubai-test-key"})
riyadh = TestClient(app, headers={"X-API-Key": "riyadh-test-key"})


def test_over_the_limit_is_429(monkeypatch):
    monkeypatch.setattr(rate_limit, "LIMIT", 3)   # small limit so the test is quick
    for _ in range(3):
        assert dubai.get("/customers").status_code == 200
    response = dubai.get("/customers")
    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 60


def test_one_store_over_the_limit_does_not_block_another(monkeypatch):
    monkeypatch.setattr(rate_limit, "LIMIT", 3)
    for _ in range(4):
        dubai.get("/customers")
    assert dubai.get("/customers").status_code == 429
    assert riyadh.get("/customers").status_code == 200


def test_counter_resets_in_a_new_minute(monkeypatch):
    monkeypatch.setattr(rate_limit, "LIMIT", 3)
    rate_limit.counters[1] = (0, 3)   # Dubai (store 1) used up its limit in an old window
    assert dubai.get("/customers").status_code == 200
