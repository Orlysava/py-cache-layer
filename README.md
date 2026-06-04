# py-cache-layer

[![PyPI version](https://img.shields.io/pypi/v/py-cache-layer.svg)](https://pypi.org/project/py-cache-layer/)
[![Python](https://img.shields.io/pypi/pyversions/py-cache-layer.svg)](https://pypi.org/project/py-cache-layer/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Tests](https://github.com/Orlysava/py-cache-layer/actions/workflows/test.yml/badge.svg)](https://github.com/Orlysava/py-cache-layer/actions)

A pluggable caching layer for Python with **Redis**, **in-memory**, and **hybrid** backends. Drop-in decorator for transparent function caching.

## Features

- **Three Backends** — Memory (thread-safe, TTL, LRU eviction), Redis (JSON/pickle), Hybrid (L1 memory + L2 Redis)
- **`@cached` Decorator** — Cache any function with one line
- **Per-Key TTL** — Fine-grained expiration control
- **Bulk Operations** — `get_many`, `set_many`, `delete_many`
- **Thread-Safe** — Memory backend handles concurrent access
- **Auto-Eviction** — Background sweep + lazy eviction of expired entries
- **Stats** — Hit/miss tracking on memory backend

## Installation

```bash
# Base (in-memory only)
pip install py-cache-layer

# With Redis support
pip install py-cache-layer[redis]

# Development
pip install py-cache-layer[dev]
```

## Quick Start

### In-Memory Cache

```python
from cache import MemoryBackend

cache = MemoryBackend(max_size=1000, default_ttl=300)

cache.set("user:42", {"name": "Alice", "role": "admin"})
user = cache.get("user:42")  # {"name": "Alice", "role": "admin"}

cache.exists("user:42")  # True
cache.delete("user:42")  # True
```

### Redis Cache

```python
import redis
from cache import RedisBackend

client = redis.Redis(host="localhost", port=6379, db=0)
cache = RedisBackend(client, prefix="myapp:")

cache.set("session:abc", {"user_id": 42}, ttl=3600)
session = cache.get("session:abc")
```

### Hybrid (Memory + Redis)

```python
from cache import MemoryBackend, RedisBackend
from cache.hybrid import HybridBackend

l2 = RedisBackend(redis_client)
cache = HybridBackend(redis=l2, l1_ttl=60, write_through=True)

# Reads hit memory first, fall back to Redis
# Writes go to both layers
cache.set("hot_key", data, ttl=300)
```

### `@cached` Decorator

```python
from cache import MemoryBackend, cached

backend = MemoryBackend()

@cached(backend, ttl=120)
def get_user(user_id: int) -> dict:
    # Expensive database query
    return db.query(f"SELECT * FROM users WHERE id = {user_id}")

user = get_user(42)    # Calls function, caches result
user = get_user(42)    # Returns cached result instantly

get_user.cache_clear() # Invalidate all cached calls
```

### Skip Condition

```python
@cached(backend, ttl=60, skip_condition=lambda x: x < 0)
def process(x: int) -> int:
    return x * 2

process(5)   # Cached
process(-1)  # Bypasses cache (skip_condition returns True)
```

## API Reference

### `CacheBackend` (ABC)

| Method | Description |
|--------|-------------|
| `get(key)` | Retrieve value (None if missing/expired) |
| `set(key, value, ttl=None)` | Store with optional TTL (seconds) |
| `delete(key)` | Remove key, returns True if existed |
| `exists(key)` | Check existence |
| `clear()` | Remove all keys |
| `keys(pattern="*")` | List keys (glob pattern) |
| `get_many(keys)` | Bulk get |
| `set_many(mapping, ttl=None)` | Bulk set |
| `delete_many(keys)` | Bulk delete |
| `get_or_set(key, factory, ttl=None)` | Get or compute-on-miss |

### `MemoryBackend` extras

- `size()` — current entry count
- `stats` — hit/miss/rate statistics
- `shutdown()` — stop background sweep

## Running Tests

```bash
pytest -v
```

## License

MIT — see [LICENSE](LICENSE)

<!-- history: 2026-05-24 -->

<!-- history: 2026-05-25 -->

<!-- history: 2026-05-25 -->

<!-- history: 2026-05-28 -->

<!-- history: 2026-06-02 -->

<!-- history: 2026-06-02 -->

<!-- history: 2026-06-04 -->
