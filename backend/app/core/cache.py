"""Optional Redis integration: dashboard caching + rate limiting.

Redis is an optimisation, never a requirement: if it is not configured or not
reachable, every helper degrades gracefully (cache miss / in-memory limiter).
"""
import json
import logging
import threading
import time

from app.core.config import get_settings

log = logging.getLogger("sentinel.cache")
_client = None
_client_checked = False


def get_redis():
    global _client, _client_checked
    if _client_checked:
        return _client
    _client_checked = True
    url = get_settings().redis_url
    if not url:
        return None
    try:
        import redis

        c = redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)
        c.ping()
        _client = c
    except Exception:  # pragma: no cover - depends on environment
        log.warning("redis_unavailable_falling_back")
        _client = None
    return _client


def _version_key(user_id) -> str:
    return f"sentinel:v:{user_id}"


def bump_user_version(user_id) -> None:
    """Invalidate every cached view for a user (called after any financial write)."""
    r = get_redis()
    if r is not None:
        try:
            r.incr(_version_key(user_id))
        except Exception:
            pass


def cache_get(user_id, name: str):
    r = get_redis()
    if r is None:
        return None
    try:
        v = r.get(_version_key(user_id)) or b"0"
        raw = r.get(f"sentinel:c:{user_id}:{name}:{v.decode()}")
        return json.loads(raw) if raw else None
    except Exception:
        return None


def cache_set(user_id, name: str, value, ttl: int = 60) -> None:
    r = get_redis()
    if r is None:
        return
    try:
        v = r.get(_version_key(user_id)) or b"0"
        r.setex(f"sentinel:c:{user_id}:{name}:{v.decode()}", ttl, json.dumps(value, default=str))
    except Exception:
        pass


# ---- rate limiting (fixed window) -------------------------------------------------
_mem_lock = threading.Lock()
_mem_counts: dict[str, tuple[int, float]] = {}


def hit_rate_limit(key: str, limit: int, window: int) -> bool:
    """Return True if this hit exceeds the limit."""
    r = get_redis()
    if r is not None:
        try:
            k = f"sentinel:rl:{key}:{int(time.time() // window)}"
            n = r.incr(k)
            if n == 1:
                r.expire(k, window)
            return n > limit
        except Exception:
            pass
    now = time.time()
    with _mem_lock:
        count, start = _mem_counts.get(key, (0, now))
        if now - start >= window:
            count, start = 0, now
        count += 1
        _mem_counts[key] = (count, start)
        return count > limit


def reset_rate_limits() -> None:
    """Test helper."""
    with _mem_lock:
        _mem_counts.clear()
