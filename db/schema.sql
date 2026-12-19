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
