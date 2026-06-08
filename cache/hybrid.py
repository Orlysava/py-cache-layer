"""Hybrid cache backend: in-memory L1 in front of Redis L2."""

from __future__ import annotations

from typing import Any

from cache.base import CacheBackend
from cache.memory import MemoryBackend


class HybridBackend(CacheBackend):
    """Two-tier cache: fast in-memory layer backed by Redis.

    Reads check memory first, then Redis (populating memory on L2 hit).
    Writes go to both layers. Deletes remove from both.

    Args:
        redis: A ``RedisBackend`` (or any ``CacheBackend``) as the L2 store.
        memory: An optional ``MemoryBackend`` for L1. Auto-created if omitted.
        l1_ttl: TTL for L1 entries (None = same as L2 TTL).
        write_through: If True, writes go to both layers immediately.
            If False, only L1 is written (L2 is lazily populated on L1 miss).
    """

    def __init__(
        self,
        redis: CacheBackend,
        memory: MemoryBackend | None = None,
        l1_ttl: int | None = None,
        write_through: bool = True,
    ) -> None:
        self._l1 = memory or MemoryBackend()
        self._l2 = redis
        self._l1_ttl = l1_ttl
        self._write_through = write_through

    @property
    def l1(self) -> MemoryBackend:
        """Access the L1 (memory) backend directly."""
        return self._l1

    @property
    def l2(self) -> CacheBackend:
        """Access the L2 (Redis) backend directly."""
        return self._l2

    def get(self, key: str) -> Any | None:
        # Try L1 first
        val = self._l1.get(key)
        if val is not None:
            return val

        # L1 miss — try L2
        val = self._l2.get(key)
        if val is not None:
            # Populate L1 for future reads
            self._l1.set(key, val, ttl=self._l1_ttl)
            return val

        return None

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        l1_ttl = self._l1_ttl if self._l1_ttl is not None else ttl
        self._l1.set(key, value, ttl=l1_ttl)
        if self._write_through:
            self._l2.set(key, value, ttl=ttl)

    def delete(self, key: str) -> bool:
        l1_deleted = self._l1.delete(key)
        l2_deleted = self._l2.delete(key)
        return l1_deleted or l2_deleted

    def exists(self, key: str) -> bool:
        return self._l1.exists(key) or self._l2.exists(key)

    def clear(self) -> int:
        l1_count = self._l1.clear()
        l2_count = self._l2.clear()
        return l1_count + l2_count

    def keys(self, pattern: str = "*") -> list[str]:
        # Union of both layers
        l1_keys = set(self._l1.keys(pattern))
        l2_keys = set(self._l2.keys(pattern))
        return sorted(l1_keys | l2_keys)

    def get_many(self, keys: list[str]) -> dict[str, Any]:
        result = {}
        remaining = []

        # Check L1
        for key in keys:
            val = self._l1.get(key)
            if val is not None:
                result[key] = val
            else:
                remaining.append(key)

        # Check L2 for misses
        if remaining:
            l2_vals = self._l2.get_many(remaining)
            for key, val in l2_vals.items():
                self._l1.set(key, val, ttl=self._l1_ttl)
                result[key] = val

        return result

    def set_many(self, mapping: dict[str, Any], ttl: int | None = None) -> None:
        l1_ttl = self._l1_ttl if self._l1_ttl is not None else ttl
        self._l1.set_many(mapping, ttl=l1_ttl)
        if self._write_through:
            self._l2.set_many(mapping, ttl=ttl)

    def __repr__(self) -> str:
        return f"<HybridBackend l1={self._l1!r} l2={self._l2!r}>"
