"""Who is calling: turns the X-API-Key header into a store, or stops the request with 401.

Every endpoint except /health asks for get_current_store, so no endpoint runs
without knowing which store is calling, and every query is filtered by that store.
"""

import hashlib

from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Store
from app.rate_limit import check_rate_limit

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def hash_key(key: str) -> str:
    """SHA-256 of the key as 64 hex characters. The same key always gives the same hash."""
    return hashlib.sha256(key.encode()).hexdigest()


def get_current_store(
    key: str | None = Security(api_key_header), db: Session = Depends(get_db)
) -> Store:
    """The store that owns this key. 401 if the key is missing or unknown, 429 if over the rate limit."""
    if key is None:
        raise HTTPException(status_code=401, detail="Missing API key")
    store = db.scalar(select(Store).where(Store.api_key_hash == hash_key(key)))
    if store is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    check_rate_limit(store.id)   # 429 if this store has used up its requests for this minute
    return store
