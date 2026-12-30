"""Local, optional Redis cache for short-lived aggregate statistics."""
import json
import os
import threading
import time
from collections import Counter

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

TTL = 5
_cache_host = "redis" if os.getenv("SERVICEPULSE_DOCKER") == "1" else "127.0.0.1"
_client = Redis(host=_cache_host, port=6379, db=0, decode_responses=True,
                socket_connect_timeout=0.3, socket_timeout=0.3,
                retry=Retry(NoBackoff(), 0), max_connections=12)
_errors = (RedisError, OSError, UnicodeError)
_counts = Counter()
_lock = threading.Lock()
_retry_at = 0.0


def _offline():
    global _retry_at
    _retry_at = time.monotonic() + 5


def _finish(value, state):
    with _lock:
        _counts[state] += 1
    return value, state


def status():
    global _retry_at
    try:
        connected = bool(_client.ping())
        if connected:
            _retry_at = 0.0
    except _errors:
        connected = False
        _offline()
    with _lock:
        return {"redis": "CONNECTED" if connected else "OFFLINE",
                "ttl_seconds": TTL, "hits": _counts["HIT"],
                "misses": _counts["MISS"], "bypasses": _counts["BYPASS"]}


def read_or_compute(service, slug, hours, latest_id, compute):
    # The new ID changes the key immediately after a check commits.
    key = (f"servicepulse:v1:stats:{slug}:{service.id}:{hours}:"
           f"{service.check_interval}:{latest_id or 0}")
    if time.monotonic() < _retry_at:
        return _finish(compute(), "BYPASS")
    try:
        raw = _client.get(key)
    except _errors:
        _offline()
        return _finish(compute(), "BYPASS")

    if raw:
        try:
            cached = json.loads(raw)
            if (isinstance(cached, dict) and cached.get("service") == service.name
                    and cached.get("hours") == hours and "total_checks" in cached
                    and "monitored_seconds" in cached and "uptime_percent" in cached):
                return _finish(cached, "HIT")
        except (ValueError, TypeError, RecursionError):
            pass

    value = compute()
    try:
        _client.set(key, json.dumps(value, allow_nan=False), ex=TTL)
    except _errors:
        _offline()
        return _finish(value, "BYPASS")
    return _finish(value, "MISS")
