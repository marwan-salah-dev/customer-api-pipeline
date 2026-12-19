"""Add a store and print its new API key once.

Usage (from the repo root): python -m app.create_store "Dubai"
Only the hash is saved, so the key can't be shown again. Give it to the store and keep it out of git.
"""

import secrets
import sys

from sqlalchemy.orm import Session

from app.auth import hash_key
from app.db import get_engine
from app.models import Store


def main():
    name = sys.argv[1]
    key = secrets.token_urlsafe(32)   # about 43 random characters
    with Session(get_engine()) as db:
        db.add(Store(name=name, api_key_hash=hash_key(key)))
        db.commit()
    print(f"Store {name!r} created. API key (shown once): {key}")


if __name__ == "__main__":
    main()
