"""Fill the test database with enough data to make the balance report slow.

Usage (from the repo root): python -m load_test.seed
Adds one store with 500 customers, 50,000 orders and 50,000 payments. Its API key is "load-test-key".
"""

import os

from sqlalchemy import text

from app.auth import hash_key
from app.db import get_engine

assert os.environ["DATABASE_URL"].endswith("_test"), "This empties the tables: use a database ending in _test"

with get_engine().begin() as conn:
    conn.execute(text("TRUNCATE payments, orders, customers, stores RESTART IDENTITY"))
    conn.execute(
        text("INSERT INTO stores (name, api_key_hash) VALUES ('Load test', :hash)"),
        {"hash": hash_key("load-test-key")},
    )
    # generate_series(1, n) gives the numbers 1 to n, so each INSERT adds n rows
    conn.execute(text("""
        INSERT INTO customers (store_id, name, email)
        SELECT 1, 'Customer ' || n, 'customer' || n || '@example.com' FROM generate_series(1, 500) AS n
    """))
    # n % 500 + 1 goes round the customer ids 1 to 500, so each customer gets 100 orders
    conn.execute(text("""
        INSERT INTO orders (customer_id, product, amount)
        SELECT n % 500 + 1, 'Pallet', 100 FROM generate_series(1, 50000) AS n
    """))
    conn.execute(text("INSERT INTO payments (order_id, amount) SELECT id, 40 FROM orders"))

print("Done: 500 customers, 50,000 orders, 50,000 payments")
