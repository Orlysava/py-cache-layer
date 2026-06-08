"""In-memory cache backend with per-key TTL support."""

from __future__ import annotations

import fnmatch
import threading
import time
from typing import Any

from cache.base import CacheBackend


class _Entry:
    """A single cache entry with expiration tracking."""

    __slots__ = ("value", "expires_at")

    def __init__(self, value: Any, ttl: int | None = None) -> None:
        self.value = value
        self.expires_at = time.monotonic() + ttl if ttl is not None else None

    @property
    def expired(self) -> bool:
        if self.expires_at is None:
            return False
        return time.monotonic() >= self.expires_at


class MemoryBackend(CacheBackend):
    """Thread-safe in-memory cache with per-key TTL.

    Expired entries are lazily evicted on access and periodically
    swept by a background cleaner.

    Args:
        max_size: Maximum number of entries (0 = unlimited).
        default_ttl: Default TTL in seconds (None = no expiry).
        sweep_interval: How often to run the background sweep (seconds).
    """

    def __init__(
        self,
        max_size: int = 0,
        default_ttl: int | None = None,
        sweep_interval: float = 60.0,
    ) -> None:
        self._store: dict[str, _Entry] = {}
        self._lock = threading.Lock()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._sweep_interval = sweep_interval
        self._hits = 0
        self._misses = 0

        # Start background sweep thread
        self._sweep_stop = threading.Event()
        self._sweep_thread = threading.Thread(
            target=self._sweep_loop, daemon=True, name="cache-sweep"
        )
        self._sweep_thread.start()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            if entry.expired:
                del self._store[key]
                self._misses += 1
                return None
            self._hits += 1
            return entry.value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        ttl = ttl if ttl is not None else self._default_ttl
        with self._lock:
            if self._max_size > 0 and len(self._store) >= self._max_size:
                if key not in self._store:
                    # Evict oldest entry (first inserted)
                    oldest = next(iter(self._store))
                    del self._store[oldest]
            self._store[key] = _Entry(value, ttl)

    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._store:
                del self._store[key]
                return True
            return False

    def exists(self, key: str) -> bool:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return False
            if entry.expired:
                del self._store[key]
                return False
            return True

    def clear(self) -> int:
        with self._lock:
            count = len(self._store)
            self._store.clear()
            return count

    def keys(self, pattern: str = "*") -> list[str]:
        with self._lock:
            self._evict_expired()
            if pattern == "*":
                return list(self._store.keys())
            return [k for k in self._store if fnmatch.fnmatch(k, pattern)]

    def size(self) -> int:
        """Return current number of (non-expired) entries."""
        with self._lock:
            self._evict_expired()
            return len(self._store)

    @property
    def stats(self) -> dict[str, int]:
        """Return cache hit/miss statistics."""
        total = self._hits + self._misses
        return {
            "hits": self._hits,
            "misses": self._misses,
            "total": total,
            "hit_rate": round(self._hits / total * 100, 2) if total > 0 else 0,
            "size": self.size(),
        }

    def _evict_expired(self) -> None:
        """Remove all expired entries. Must hold self._lock."""
        now = time.monotonic()
        expired = [k for k, v in self._store.items() if v.expires_at is not None and now >= v.expires_at]
        for k in expired:
            del self._store[k]

    def _sweep_loop(self) -> None:
        """Background thread that periodically evicts expired entries."""
        while not self._sweep_stop.wait(self._sweep_interval):
            with self._lock:
                self._evict_expired()

    def shutdown(self) -> None:
        """Stop the background sweep thread."""
        self._sweep_stop.set()
        self._sweep_thread.join(timeout=2.0)

    def __del__(self) -> None:
        try:
            self.shutdown()
        except Exception:
            pass

    def __repr__(self) -> str:
        return f"<MemoryBackend size={self.size()} max_size={self._max_size}>"
