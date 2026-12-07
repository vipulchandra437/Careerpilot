import time
from threading import Lock

# Simple in-process cache (per instance). Use Redis/Vercel KV for shared multi-instance caching.
_store: dict[str, tuple[float, object]] = {}
_inflight: dict[str, Lock] = {}
_lock = Lock()
MAX_ENTRIES = 256


def get(key: str):
    item = _store.get(key)
    if not item:
        return None, False
    exp, value = item
    if exp < time.monotonic():
        _store.pop(key, None)
        return None, False
    return value, True


def set(key: str, value: object, ttl_seconds: int = 60):
    # enforce simple size limit
    if len(_store) >= MAX_ENTRIES:
        # drop expired first, then oldest-ish arbitrary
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
