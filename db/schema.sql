-- Customers table.
-- Run by the tests (CI) and by every deploy job before the new code goes live.
-- IF NOT EXISTS makes it safe to run again: an existing table is left as it is,
-- so changing a column on a table that already exists needs a separate change.
-- Must match the ORM model in app/models.py.
CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the database generates it
    name       VARCHAR(100) NOT NULL,
    email      VARCHAR(254) NOT NULL UNIQUE,                      -- no duplicates; the API returns 409
    phone      VARCHAR(20),                                       -- optional
    active     BOOLEAN NOT NULL DEFAULT TRUE,                     -- FALSE = soft deleted
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()                 -- set by the ORM on every update
);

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
