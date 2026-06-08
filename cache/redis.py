"""Redis cache backend using the redis-py library."""

from __future__ import annotations

import json
from typing import Any

from cache.base import CacheBackend


class RedisBackend(CacheBackend):
    """Redis-backed cache with JSON serialization.

    Requires the ``redis`` package: ``pip install py-cache-layer[redis]``

    Args:
        client: A ``redis.Redis`` instance.
        prefix: Key prefix to namespace cache entries.
        serializer: 'json' (default) or 'pickle'.
    """

    def __init__(
        self,
        client: Any,  # redis.Redis
        prefix: str = "cache:",
        serializer: str = "json",
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._serializer = serializer

        if serializer not in ("json", "pickle"):
            raise ValueError(f"Unsupported serializer: {serializer!r}")

    def _key(self, key: str) -> str:
        return f"{self._prefix}{key}"

    def _serialize(self, value: Any) -> bytes:
        if self._serializer == "json":
            return json.dumps(value, default=str).encode("utf-8")
        import pickle
        return pickle.dumps(value)

    def _deserialize(self, data: bytes) -> Any:
        if self._serializer == "json":
            return json.loads(data.decode("utf-8"))
        import pickle
        return pickle.loads(data)  # noqa: S301

    def get(self, key: str) -> Any | None:
        raw = self._client.get(self._key(key))
        if raw is None:
            return None
        return self._deserialize(raw)

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        serialized = self._serialize(value)
        if ttl is not None:
            self._client.setex(self._key(key), ttl, serialized)
        else:
            self._client.set(self._key(key), serialized)

    def delete(self, key: str) -> bool:
        return bool(self._client.delete(self._key(key)))

    def exists(self, key: str) -> bool:
        return bool(self._client.exists(self._key(key)))

    def clear(self) -> int:
        """Delete all keys with this prefix. Use with caution in production."""
        count = 0
        cursor = 0
        pattern = f"{self._prefix}*"
        while True:
            cursor, keys = self._client.scan(cursor, match=pattern, count=100)
            if keys:
                count += self._client.delete(*keys)
            if cursor == 0:
                break
        return count

    def keys(self, pattern: str = "*") -> list[str]:
        full_pattern = f"{self._prefix}{pattern}"
        result = []
        cursor = 0
        while True:
            cursor, keys = self._client.scan(cursor, match=full_pattern, count=100)
            for k in keys:
                if isinstance(k, bytes):
                    k = k.decode("utf-8")
                result.append(k[len(self._prefix) :])
            if cursor == 0:
                break
        return result

    def get_many(self, keys: list[str]) -> dict[str, Any]:
        if not keys:
            return {}
        prefixed = [self._key(k) for k in keys]
        values = self._client.mget(prefixed)
        result = {}
        for key, raw in zip(keys, values):
            if raw is not None:
                result[key] = self._deserialize(raw)
        return result

    def set_many(self, mapping: dict[str, Any], ttl: int | None = None) -> None:
        if not mapping:
            return
        if ttl is not None:
            # Redis doesn't support mset with TTL, use pipeline
            pipe = self._client.pipeline()
            for key, value in mapping.items():
                pipe.setex(self._key(key), ttl, self._serialize(value))
            pipe.execute()
        else:
            serialized = {self._key(k): self._serialize(v) for k, v in mapping.items()}
            self._client.mset(serialized)

    def __repr__(self) -> str:
        return f"<RedisBackend prefix={self._prefix!r}>"
