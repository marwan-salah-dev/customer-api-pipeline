-- Stores: one row per store. The API key itself is never stored, only its SHA-256 hash
-- (64 hex characters), so a copy of the database doesn't give anyone a working key.
CREATE TABLE IF NOT EXISTS stores (
    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name         VARCHAR(100) NOT NULL UNIQUE,
    api_key_hash CHAR(64) NOT NULL UNIQUE                         -- UNIQUE also makes the key lookup fast
);

-- Customers table. Each customer belongs to one store.
-- Run by the tests (CI) and by every deploy job before the new code goes live.
-- IF NOT EXISTS makes it safe to run again: an existing table is left as it is,
-- so changing a column on a table that already exists needs a separate change.
-- Must match the ORM model in app/models.py.
CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the database generates it
    store_id   INTEGER NOT NULL REFERENCES stores (id),           -- the store that owns this customer
    name       VARCHAR(100) NOT NULL,
    email      VARCHAR(254) NOT NULL,                             -- unique per store (index below); the API returns 409
    phone      VARCHAR(20),                                       -- optional
    active     BOOLEAN NOT NULL DEFAULT TRUE,                     -- FALSE = soft deleted
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()                 -- set by the ORM on every update
);

-- Email is unique per store: two stores can each have ali@x.com, one store can't have it twice.
-- store_id comes first, so the same index also finds "all of this store's customers" quickly.
CREATE UNIQUE INDEX IF NOT EXISTS ux_customers_store_email ON customers (store_id, email);

-- Orders table: each order belongs to one customer (the foreign key).
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the database generates it
    customer_id INTEGER NOT NULL REFERENCES customers (id),        -- must be an existing customer
    product     VARCHAR(100) NOT NULL,
    amount      NUMERIC(10, 2) NOT NULL CHECK (amount > 0),        -- exact money, never 0 or negative
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Postgres doesn't index a foreign key by itself; joins on customer_id need it.
CREATE INDEX IF NOT EXISTS ix_orders_customer_id ON orders (customer_id);

-- Payments table: each payment pays (part of) one order, so an order can have several payments.
CREATE TABLE IF NOT EXISTS payments (
    id       INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders (id),               -- must be an existing order
    amount   NUMERIC(10, 2) NOT NULL CHECK (amount > 0),
    paid_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_payments_order_id ON payments (order_id);

-- View: each customer's balance (what they ordered, paid and still owe), for every store.
-- A view stores the query, not the data: every SELECT from it runs this on the current tables.
-- Orders and payments are added up separately (the two WITH parts) so nothing is counted twice.
-- Callers filter by store: SELECT * FROM customer_balances WHERE store_id = 1
CREATE OR REPLACE VIEW customer_balances AS
WITH order_totals AS (
    SELECT orders.customer_id, COUNT(*) AS order_count, SUM(orders.amount) AS total_ordered
    FROM orders
    GROUP BY orders.customer_id
),
payment_totals AS (
    SELECT orders.customer_id, SUM(payments.amount) AS total_paid
    FROM payments
    INNER JOIN orders ON orders.id = payments.order_id
    GROUP BY orders.customer_id
)
SELECT customers.store_id,
       customers.id AS customer_id,
       customers.name,
       COALESCE(order_totals.order_count, 0) AS order_count,
       COALESCE(order_totals.total_ordered, 0) AS total_ordered,
       COALESCE(payment_totals.total_paid, 0) AS total_paid,
       COALESCE(order_totals.total_ordered, 0) - COALESCE(payment_totals.total_paid, 0) AS balance
FROM customers
LEFT JOIN order_totals ON order_totals.customer_id = customers.id
LEFT JOIN payment_totals ON payment_totals.customer_id = customers.id;

-- Stored function: add a payment with the business rules inside the database, so every app
-- that writes payments gets the same checks, even one that doesn't go through the API.
-- Called with: SELECT * FROM add_payment(store_id, order_id, amount)
-- Errors: P0002 (no_data_found) = order unknown or another store's; 23514 (check_violation) = pays too much.
CREATE OR REPLACE FUNCTION add_payment(p_store_id INTEGER, p_order_id INTEGER, p_amount NUMERIC)
RETURNS payments
LANGUAGE plpgsql AS $$
DECLARE
    v_order_amount NUMERIC;
    v_paid         NUMERIC;
    v_payment      payments;
BEGIN
    -- this store's order, locked until the transaction ends so two payments can't both pass
    SELECT orders.amount INTO v_order_amount
    FROM orders
    JOIN customers ON customers.id = orders.customer_id
    WHERE orders.id = p_order_id AND customers.store_id = p_store_id
    FOR UPDATE OF orders;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Order not found' USING ERRCODE = 'no_data_found';
    END IF;

    SELECT COALESCE(SUM(amount), 0) INTO v_paid FROM payments WHERE order_id = p_order_id;
    IF p_amount > v_order_amount - v_paid THEN
        RAISE EXCEPTION 'Payment is more than the % still owed on this order', v_order_amount - v_paid
            USING ERRCODE = 'check_violation';
    END IF;

    INSERT INTO payments (order_id, amount) VALUES (p_order_id, p_amount)
    RETURNING * INTO v_payment;
    RETURN v_payment;
END
$$;
