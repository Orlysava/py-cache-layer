"""Decorator for transparent function-level caching."""

from __future__ import annotations

import functools
import hashlib
import inspect
from typing import Any, Callable

from cache.base import CacheBackend


def _make_cache_key(func: Callable, args: tuple, kwargs: dict, key_prefix: str) -> str:
    """Build a deterministic cache key from function name and arguments."""
    # Include the module + qualname to avoid collisions
    func_id = f"{func.__module__}.{func.__qualname__}"

    # Build a stable repr of arguments
    parts = [func_id]
    if key_prefix:
        parts.insert(0, key_prefix)
    for arg in args:
        parts.append(repr(arg))
    for k in sorted(kwargs):
        parts.append(f"{k}={kwargs[k]!r}")

    raw = "|".join(parts)
    # Hash to keep keys short
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"fn:{func_id}:{digest}"


def cached(
    backend: CacheBackend,
    ttl: int | None = 300,
    key_prefix: str = "",
    key_builder: Callable | None = None,
    skip_condition: Callable[..., bool] | None = None,
) -> Callable:
    """Decorator that caches function return values.

    Args:
        backend: The cache backend to store results in.
        ttl: Time-to-live in seconds (default: 5 minutes).
        key_prefix: Optional prefix for all cache keys.
        key_builder: Custom ``(func, args, kwargs) -> key`` function.
        skip_condition: If provided and returns True for the given args,
            the cache is bypassed and the function is called directly.

    Example::

        from cache import MemoryBackend, cached

        backend = MemoryBackend()

        @cached(backend, ttl=60)
        def expensive_query(user_id: int) -> dict:
            # ... slow database query ...
            return {"id": user_id, "name": "Alice"}
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Check skip condition
            if skip_condition and skip_condition(*args, **kwargs):
                return func(*args, **kwargs)

            # Build cache key
            if key_builder:
                cache_key = key_builder(func, args, kwargs)
            else:
                cache_key = _make_cache_key(func, args, kwargs, key_prefix)

            # Try cache
            result = backend.get(cache_key)
            if result is not None:
                return result

            # Cache miss — call function
            result = func(*args, **kwargs)
            backend.set(cache_key, result, ttl=ttl)
            return result

        # Attach cache management methods
        wrapper.cache_backend = backend  # type: ignore[attr-defined]
        wrapper.cache_clear = lambda: _clear_func_cache(backend, func, key_prefix)  # type: ignore[attr-defined]
        wrapper.cache_key = lambda *a, **kw: (  # type: ignore[attr-defined]
            key_builder(func, a, kw) if key_builder else _make_cache_key(func, a, kw, key_prefix)
        )

        return wrapper
    return decorator


def _clear_func_cache(backend: CacheBackend, func: Callable, prefix: str) -> int:
    """Remove all cached entries for a decorated function."""
    func_id = f"{func.__module__}.{func.__qualname__}"
    pattern = f"*{func_id}*"
    if prefix:
        pattern = f"{prefix}*{func_id}*"
    keys = backend.keys(pattern)
    return backend.delete_many(keys)
