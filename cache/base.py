"""Abstract base class for cache backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class CacheBackend(ABC):
    """Abstract base class that all cache backends must implement.

    Provides a unified interface for get/set/delete/exists/clear operations.
    All keys are strings; values are arbitrary Python objects.
    """

    @abstractmethod
    def get(self, key: str) -> Any | None:
        """Retrieve a value by key. Returns None if not found or expired."""

    @abstractmethod
    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """Store a value with an optional TTL in seconds."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete a key. Returns True if the key existed."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check if a key exists and is not expired."""

    @abstractmethod
    def clear(self) -> int:
        """Remove all keys. Returns the number of keys removed."""

    @abstractmethod
    def keys(self, pattern: str = "*") -> list[str]:
        """Return keys matching the given glob pattern."""

    def get_many(self, keys: list[str]) -> dict[str, Any]:
        """Retrieve multiple values at once. Missing keys are omitted."""
        result = {}
        for key in keys:
            val = self.get(key)
            if val is not None:
                result[key] = val
        return result

    def set_many(self, mapping: dict[str, Any], ttl: int | None = None) -> None:
        """Store multiple key-value pairs at once."""
        for key, value in mapping.items():
            self.set(key, value, ttl=ttl)

    def delete_many(self, keys: list[str]) -> int:
        """Delete multiple keys. Returns number actually deleted."""
        return sum(1 for k in keys if self.delete(k))

    def get_or_set(self, key: str, factory: Any, ttl: int | None = None) -> Any:
        """Get a value, or compute and store it if missing.

        Args:
            key: Cache key
            factory: Callable that returns the value to store
            ttl: Optional TTL in seconds
        """
        val = self.get(key)
        if val is not None:
            return val
        val = factory() if callable(factory) else factory
        self.set(key, val, ttl=ttl)
        return val

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"
