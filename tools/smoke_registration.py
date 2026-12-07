#!/usr/bin/env python3
"""Exercise the staff registration path with fictional prospects only."""

import argparse
import json
import math
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def request_json(base_url, path, payload, *, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(
        base_url + path,
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, b""
    except (URLError, TimeoutError, OSError):
        return 0, b""


def warm(base_url):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            with urlopen(base_url + "/health/ready", timeout=5) as response:
                if response.status == 200:
                    return True
        except (HTTPError, URLError, TimeoutError, OSError):
            pass
        time.sleep(2)
    return False


def register(base_url, token, number):
    payload = {
        "first_name": "Smoke",
        "last_name": f"Test {number:03d}",
        "email": f"smoke.{number:03d}@example.com",
        "phone": f"98{number:07d}",
        "program": "mia",
        "channel": "whatsapp",
        "preferred_contact": "whatsapp",
        "consent": True,
    }
    start = time.monotonic()
    status, _ = request_json(base_url, "/api/v1/registrations/", payload, token=token)
    return status, (time.monotonic() - start) * 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--duration", type=float, default=300)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--warm", action="store_true")
    args = parser.parse_args()

    if not (1 <= args.count <= 9_999_999 and args.duration >= 0 and args.workers >= 1):
        parser.error("count and workers must be positive; duration must be non-negative")
    password = os.environ.get("SMOKE_PASSWORD")
    if not password:
        parser.error("SMOKE_PASSWORD must be set in the environment")
    base_url = args.base_url.rstrip("/")

    if args.warm and not warm(base_url):
        print("Warm-up failed: readiness did not return 200 within 120 seconds.", file=sys.stderr)
        return 1

    status, body = request_json(
        base_url,
        "/api/v1/auth/token/",
        {"username": args.email, "password": password},
    )
    if status != 200:
        print(f"Authentication failed (HTTP {status or 'network error'}).", file=sys.stderr)
        return 1
    try:
        token = json.loads(body)["access"]
    except (ValueError, KeyError, TypeError):
        print("Authentication response did not contain an access token.", file=sys.stderr)
        return 1

    started = time.monotonic()
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = []
        for number in range(1, args.count + 1):
            scheduled = started + (number - 1) * args.duration / args.count
            delay = scheduled - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            futures.append(executor.submit(register, base_url, token, number))
        for future in as_completed(futures):
            results.append(future.result())

    latencies = sorted(elapsed for _, elapsed in results)
    created = sum(status == 201 for status, _ in results)
    client_errors = sum(400 <= status < 500 for status, _ in results)
    server_errors = sum(status == 0 or status >= 500 for status, _ in results)
    p50 = statistics.median(latencies)
    p95 = latencies[math.ceil(0.95 * len(latencies)) - 1]
    longest = latencies[-1]
    passed = created == args.count and server_errors == 0 and p95 < 1000
    print(
        f"Registrations: {args.count} sent · {created} created (201) · "
        f"{client_errors} client errors (4xx) · {server_errors} server errors (5xx/network)"
    )
    print(f"Latency: p50 {p50:.0f} ms · p95 {p95:.0f} ms · max {longest:.0f} ms")
    print(f"Result: {'PASS' if passed else 'FAIL'} (0 server errors, p95 < 1000 ms)")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
