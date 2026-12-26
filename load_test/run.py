"""Load test: many users ask for the balance report at the same time.

Usage (with the API running): python load_test/run.py 100
100 is the number of users. Each user sends 10 requests, one after the other.
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

URL = "http://127.0.0.1:8000/reports/balances"
HEADERS = {"X-API-Key": "load-test-key"}   # the store made by load_test/seed.py
USERS = int(sys.argv[1])
REQUESTS_PER_USER = 10


def one_user(user_number):
    """Send this user's requests. Returns (status code, seconds it took) for each one."""
    results = []
    with httpx.Client(headers=HEADERS, timeout=120) as client:
        for _ in range(REQUESTS_PER_USER):
            start = time.perf_counter()
            try:
                status = client.get(URL).status_code
            except httpx.HTTPError:   # no answer at all: timed out or the connection dropped
                status = None
            results.append((status, time.perf_counter() - start))
    return results


start = time.perf_counter()
results = []
with ThreadPoolExecutor(max_workers=USERS) as pool:   # one thread per user, so they all run at once
    for user_results in pool.map(one_user, range(USERS)):
        results.extend(user_results)
total_seconds = time.perf_counter() - start

times = sorted(seconds for status, seconds in results if status == 200)
print(f"{USERS} users, {len(results)} requests, {len(results) - len(times)} failed")
print(f"Requests per second: {len(results) / total_seconds:.0f}")
if times:
    print(f"Median: {times[len(times) // 2]:.3f} s")             # half the requests were faster than this
    print(f"95th percentile: {times[int(len(times) * 0.95)]:.3f} s")   # 95% were faster than this
