"""Rate limiting: each store may make LIMIT requests per minute, then gets 429 until the next minute.

Fixed window: time is cut into one-minute blocks and each store has a counter per block.
Counters live in this process's memory: fine for one instance. With several instances
(or to survive restarts) they would move to Redis, or Azure API Management would do this.
"""

import os
import threading
import time

from fastapi import HTTPException

LIMIT = int(os.environ.get("RATE_LIMIT", "60"))   # requests per store per window; the load test raises it
WINDOW = 60   # window length in seconds

# store_id -> (window number, requests counted in that window)
counters: dict[int, tuple[int, int]] = {}
lock = threading.Lock()   # requests run in parallel threads; only one may update the counters at a time


def check_rate_limit(store_id: int) -> None:
    """Count this request for the store. 429 with Retry-After if the store is over the limit."""
    now = time.time()
    window = int(now // WINDOW)   # which one-minute block we're in; goes up by 1 every 60 s
    with lock:
        counted_window, count = counters.get(store_id, (window, 0))
        if counted_window != window:   # a new minute has started: count from 0 again
            count = 0
        if count >= LIMIT:
            retry_after = WINDOW - int(now % WINDOW)   # seconds until the next block starts
            raise HTTPException(
                status_code=429, detail="Too many requests", headers={"Retry-After": str(retry_after)}
            )
        counters[store_id] = (window, count + 1)
