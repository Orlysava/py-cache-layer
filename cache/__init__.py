"""py-cache-layer: Pluggable caching with Redis, in-memory, and hybrid backends."""

from cache.base import CacheBackend
from cache.memory import MemoryBackend
from cache.decorators import cached

__all__ = ["CacheBackend", "MemoryBackend", "cached"]

# Conditionally import Redis/Hybrid backends if redis is installed
try:
    from cache.redis import RedisBackend  # noqa: F401
    from cache.hybrid import HybridBackend  # noqa: F401

    __all__ += ["RedisBackend", "HybridBackend"]
except ImportError:
    pass

__version__ = "1.0.0"
