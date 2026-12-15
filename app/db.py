"""Database setup: the engine, sessions and the base class for the ORM models.

The connection string comes from DATABASE_URL. On a laptop it can sit in a local
.env file (git-ignored, copy .env.example); in CI and Azure it's a real environment
variable. A real environment variable always wins over .env, so CI and Azure
behave exactly as before and no secret is in the repo.
"""

import os
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# Reads .env from the repo root if there is one; does nothing in CI and Azure
load_dotenv()


class Base(DeclarativeBase):
    """Parent class of every table model (see app/models.py)."""


def database_url() -> str:
    # DATABASE_URL is written as postgresql://... everywhere (CI, Azure app
    # settings). SQLAlchemy needs to be told which driver to use, so we add
    # +psycopg here instead of changing the setting in every environment.
    url = os.environ["DATABASE_URL"]
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


@lru_cache
def get_engine():
    """Create the engine once, the first time it is needed.

    The engine keeps a pool of open connections and reuses them between
    requests. pool_pre_ping checks a connection still works before using it,
    because Azure closes idle connections.
    Set SQL_ECHO=1 to print every SQL statement the ORM sends to the database.
    """
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        echo=os.environ.get("SQL_ECHO") == "1",
    )


def get_db():
    """Give each request its own session and close it when the request ends.

    FastAPI calls this for every endpoint that asks for `db: Session = Depends(get_db)`.
    """
    session_factory = sessionmaker(bind=get_engine())
    with session_factory() as session:
        yield session
