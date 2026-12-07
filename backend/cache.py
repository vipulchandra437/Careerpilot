import time
from threading import Lock

# Simple in-process cache (per instance). Use Redis/Vercel KV for shared multi-instance caching.
_store: dict[str, tuple[float, object]] = {}
_key_locks: dict[str, Lock] = {}
_lock = Lock()
MAX_ENTRIES = 256
_stats = {"hits": 0, "misses": 0}


def _key_lock(key: str) -> Lock:
    with _lock:
        if key not in _key_locks:
            _key_locks[key] = Lock()
        return _key_locks[key]


def get(key: str):
    item = _store.get(key)
    if not item:
        _stats["misses"] += 1
        return None, False
    exp, value = item
    if exp < time.monotonic():
        _store.pop(key, None)
        _stats["misses"] += 1
        return None, False
    _stats["hits"] += 1
    return value, True


def set(key: str, value: object, ttl_seconds: int = 60):
    # enforce simple size limit
    if len(_store) >= MAX_ENTRIES:
        now = time.monotonic()
        expired = [k for k, (exp, _) in _store.items() if exp < now]
        for k in expired:
            _store.pop(k, None)
        if len(_store) >= MAX_ENTRIES:
            _store.pop(next(iter(_store)))
    _store[key] = (time.monotonic() + ttl_seconds, value)


def delete(key: str):
    _store.pop(key, None)


def clear(prefix: str = ""):
    if not prefix:
        _store.clear()
        return
    for k in list(_store.keys()):
        if k.startswith(prefix):
            _store.pop(k, None)


def stats() -> dict:
    return {"entries": len(_store), **_stats, "max_entries": MAX_ENTRIES}


def locked(key: str):
    """Single-flight lock for stampede prevention."""
    return _key_lock(key)
