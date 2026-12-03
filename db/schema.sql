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
