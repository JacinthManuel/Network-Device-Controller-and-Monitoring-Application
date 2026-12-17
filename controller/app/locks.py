"""One re-entrant lock per device, so a health check and a config push never overlap."""
import threading

_guard = threading.Lock()
_locks: dict = {}


def device_lock(pk: int) -> threading.RLock:
    with _guard:
        return _locks.setdefault(pk, threading.RLock())
