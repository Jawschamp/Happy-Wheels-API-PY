"""Optional in-memory TTL cache for idempotent GETs / identical POSTs."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Hashable


@dataclass
class _Entry:
    value: Any
    expires_at: float


class TTLCache:
    """Thread-safe in-memory cache with per-entry TTL and max size."""

    def __init__(self, maxsize: int = 256, ttl: float = 60.0) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be >= 1")
        if ttl <= 0:
            raise ValueError("ttl must be > 0")
        self._maxsize = maxsize
        self._ttl = ttl
        self._data: dict[Hashable, _Entry] = {}
        self._lock = threading.RLock()

    @property
    def ttl(self) -> float:
        return self._ttl

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def get(self, key: Hashable) -> Any | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            if entry.expires_at < time.monotonic():
                self._data.pop(key, None)
                return None
            return entry.value

    def set(self, key: Hashable, value: Any) -> None:
        with self._lock:
            if len(self._data) >= self._maxsize and key not in self._data:
                # Drop an arbitrary expired entry first, else the oldest inserted.
                now = time.monotonic()
                expired = [k for k, v in self._data.items() if v.expires_at < now]
                if expired:
                    self._data.pop(expired[0], None)
                else:
                    self._data.pop(next(iter(self._data)))
            self._data[key] = _Entry(value=value, expires_at=time.monotonic() + self._ttl)

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, Hashable):
            return False
        return self.get(key) is not None
