"""Tests for MemoryBackend."""

import time
import threading

import pytest

from cache.memory import MemoryBackend
from cache.decorators import cached


@pytest.fixture
def cache():
    """Create a fresh MemoryBackend for each test."""
    backend = MemoryBackend(sweep_interval=60.0)
    yield backend
    backend.shutdown()


class TestMemoryBackend:
    def test_set_and_get(self, cache: MemoryBackend):
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_key(self, cache: MemoryBackend):
        assert cache.get("nonexistent") is None

    def test_set_with_ttl_expiry(self, cache: MemoryBackend):
        cache.set("ttl_key", "data", ttl=1)
        assert cache.get("ttl_key") == "data"
        time.sleep(1.1)
        assert cache.get("ttl_key") is None

    def test_set_default_ttl(self):
        cache = MemoryBackend(default_ttl=1, sweep_interval=60.0)
        cache.set("auto_ttl", "value")
        assert cache.get("auto_ttl") == "value"
        time.sleep(1.1)
        assert cache.get("auto_ttl") is None
        cache.shutdown()

    def test_delete_existing(self, cache: MemoryBackend):
        cache.set("del_key", "value")
        assert cache.delete("del_key") is True
        assert cache.get("del_key") is None

    def test_delete_missing(self, cache: MemoryBackend):
        assert cache.delete("nope") is False

    def test_exists(self, cache: MemoryBackend):
        cache.set("ex", 1)
        assert cache.exists("ex") is True
        assert cache.exists("nope") is False

    def test_exists_expired(self, cache: MemoryBackend):
        cache.set("exp", 1, ttl=1)
        assert cache.exists("exp") is True
        time.sleep(1.1)
        assert cache.exists("exp") is False

    def test_clear(self, cache: MemoryBackend):
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        removed = cache.clear()
        assert removed == 3
        assert cache.size() == 0

    def test_keys_all(self, cache: MemoryBackend):
        cache.set("x", 1)
        cache.set("y", 2)
        cache.set("z", 3)
        keys = cache.keys()
        assert set(keys) == {"x", "y", "z"}

    def test_keys_pattern(self, cache: MemoryBackend):
        cache.set("user:1", "alice")
        cache.set("user:2", "bob")
        cache.set("post:1", "hello")
        keys = cache.keys("user:*")
        assert set(keys) == {"user:1", "user:2"}

    def test_max_size_eviction(self):
        cache = MemoryBackend(max_size=3, sweep_interval=60.0)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)  # should evict "a"
        assert cache.get("a") is None
        assert cache.get("d") == 4
        assert cache.size() == 3
        cache.shutdown()

    def test_overwrite_existing_key(self, cache: MemoryBackend):
        cache.set("key", "old")
        cache.set("key", "new")
        assert cache.get("key") == "new"

    def test_stats(self, cache: MemoryBackend):
        cache.set("a", 1)
        cache.get("a")  # hit
        cache.get("b")  # miss
        stats = cache.stats
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["hit_rate"] == 50.0

    def test_get_many(self, cache: MemoryBackend):
        cache.set("x", 10)
        cache.set("y", 20)
        result = cache.get_many(["x", "y", "z"])
        assert result == {"x": 10, "y": 20}

    def test_set_many(self, cache: MemoryBackend):
        cache.set_many({"a": 1, "b": 2, "c": 3}, ttl=60)
        assert cache.get("a") == 1
        assert cache.get("b") == 2
        assert cache.get("c") == 3

    def test_delete_many(self, cache: MemoryBackend):
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        removed = cache.delete_many(["a", "b", "z"])
        assert removed == 2
        assert cache.get("a") is None
        assert cache.get("c") == 3

    def test_get_or_set(self, cache: MemoryBackend):
        call_count = 0

        def factory():
            nonlocal call_count
            call_count += 1
            return "computed"

        val1 = cache.get_or_set("key", factory)
        val2 = cache.get_or_set("key", factory)
        assert val1 == "computed"
        assert val2 == "computed"
        assert call_count == 1  # factory called only once

    def test_thread_safety(self, cache: MemoryBackend):
        errors = []

        def writer(start: int):
            try:
                for i in range(100):
                    cache.set(f"t:{start + i}", i)
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                for _ in range(100):
                    cache.get("t:0")
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer, args=(i * 100,)) for i in range(4)]
        threads += [threading.Thread(target=reader) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Thread safety errors: {errors}"

    def test_complex_values(self, cache: MemoryBackend):
        data = {"list": [1, 2, 3], "nested": {"a": True}}
        cache.set("complex", data)
        assert cache.get("complex") == data

    def test_repr(self, cache: MemoryBackend):
        r = repr(cache)
        assert "MemoryBackend" in r


class TestCachedDecorator:
    def test_basic_caching(self, cache: MemoryBackend):
        call_count = 0

        @cached(cache, ttl=60)
        def add(a: int, b: int) -> int:
            nonlocal call_count
            call_count += 1
            return a + b

        assert add(1, 2) == 3
        assert add(1, 2) == 3
        assert call_count == 1

    def test_different_args_different_cache(self, cache: MemoryBackend):
        @cached(cache, ttl=60)
        def double(x: int) -> int:
            return x * 2

        assert double(3) == 6
        assert double(5) == 10
        # Both should be cached independently
        assert double(3) == 6
        assert double(5) == 10

    def test_ttl_expiry(self, cache: MemoryBackend):
        call_count = 0

        @cached(cache, ttl=1)
        def compute() -> str:
            nonlocal call_count
            call_count += 1
            return "result"

        compute()
        assert call_count == 1
        time.sleep(1.1)
        compute()
        assert call_count == 2

    def test_cache_clear(self, cache: MemoryBackend):
        call_count = 0

        @cached(cache, ttl=60)
        def fn(x: int) -> int:
            nonlocal call_count
            call_count += 1
            return x

        fn(1)
        fn(2)
        assert call_count == 2
        fn.cache_clear()
        fn(1)
        assert call_count == 3

    def test_skip_condition(self, cache: MemoryBackend):
        call_count = 0

        @cached(cache, ttl=60, skip_condition=lambda x: x < 0)
        def abs_val(x: int) -> int:
            nonlocal call_count
            call_count += 1
            return abs(x)

        assert abs_val(5) == 5
        assert abs_val(5) == 5
        assert call_count == 1  # cached

        assert abs_val(-3) == 3
        assert abs_val(-3) == 3
        assert call_count == 3  # skipped cache each time

    def test_preserves_metadata(self, cache: MemoryBackend):
        @cached(cache, ttl=60)
        def documented(x: int) -> int:
            """This function has docs."""
            return x

        assert documented.__name__ == "documented"
        assert documented.__doc__ == "This function has docs."
