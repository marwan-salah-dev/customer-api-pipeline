"""Cache for the balance report: keep each store's last result in memory and reuse it.

The report adds up every order and payment, so it is slow to build, but it only changes
when someone writes. A saved report is thrown away in two ways:
    1. it gets too old (CACHE_SECONDS)
    2. the store changes a customer, order or payment (clear_report)

It lives in this process's memory: fine for one instance. With several instances
it would move to Redis, so they all share one copy.
"""

import os
import time

# How long a saved report can be used. 0 switches the cache off (for the load test's "before" run).
CACHE_SECONDS = int(os.environ.get("CACHE_SECONDS", "30"))

# store_id -> (when it was saved, the report)
reports: dict[int, tuple[float, list]] = {}


def get_report(store_id: int) -> list | None:
    """This store's saved report, or None if there isn't one or it is too old."""
    saved = reports.get(store_id)
    if saved is None:
        return None
    saved_at, report = saved
    if time.time() - saved_at >= CACHE_SECONDS:
        return None
    return report


def save_report(store_id: int, report: list) -> None:
    reports[store_id] = (time.time(), report)


def clear_report(store_id: int) -> None:
    """Forget this store's report. Called after every commit that changes what it shows."""
    reports.pop(store_id, None)   # None: no error if nothing was saved
