"""测试 LRU 缓存"""

import pytest

from lyncui.libs.lru_cache import LruCache


class TestLruCache:
    def test_default_creation(self):
        cache = LruCache()
        assert len(cache) == 0
        assert cache._max_size == 64

    def test_custom_max_size(self):
        cache = LruCache(max_size=10)
        assert cache._max_size == 10

    def test_max_size_at_least_one(self):
        cache = LruCache(max_size=0)
        assert cache._max_size == 1
        cache2 = LruCache(max_size=-5)
        assert cache2._max_size == 1

    def test_set_and_get(self):
        cache = LruCache()
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_nonexistent(self):
        cache = LruCache()
        assert cache.get("nonexistent") is None

    def test_get_default_value(self):
        cache = LruCache()
        assert cache.get("nonexistent", "default") == "default"

    def test_set_overwrites_existing(self):
        cache = LruCache()
        cache.set("key", "old")
        cache.set("key", "new")
        assert cache.get("key") == "new"
        assert len(cache) == 1

    def test_contains(self):
        cache = LruCache()
        cache.set("key", "value")
        assert "key" in cache
        assert "nonexistent" not in cache

    def test_len(self):
        cache = LruCache()
        assert len(cache) == 0
        cache.set("a", 1)
        cache.set("b", 2)
        assert len(cache) == 2

    def test_delete(self):
        cache = LruCache()
        cache.set("key", "value")
        cache.delete("key")
        assert "key" not in cache
        assert len(cache) == 0

    def test_delete_nonexistent(self):
        cache = LruCache()
        cache.delete("nonexistent")
        assert len(cache) == 0

    def test_clear(self):
        cache = LruCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.clear()
        assert len(cache) == 0
        assert "a" not in cache

    def test_lru_eviction(self):
        cache = LruCache(max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("d", 4)
        assert len(cache) == 3
        assert "a" not in cache
        assert cache.get("b") == 2
        assert cache.get("c") == 3
        assert cache.get("d") == 4

    def test_lru_access_moves_to_end(self):
        cache = LruCache(max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.get("a")
        cache.set("d", 4)
        assert "b" not in cache
        assert cache.get("a") == 1

    def test_set_existing_moves_to_end(self):
        cache = LruCache(max_size=3)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        cache.set("a", 10)
        cache.set("d", 4)
        assert "b" not in cache
        assert cache.get("a") == 10

    def test_getitem(self):
        cache = LruCache()
        cache["key"] = "value"
        assert cache["key"] == "value"

    def test_getitem_key_error(self):
        cache = LruCache()
        with pytest.raises(KeyError):
            _ = cache["nonexistent"]

    def test_setitem(self):
        cache = LruCache()
        cache["key"] = "value"
        assert cache.get("key") == "value"

    def test_values(self):
        cache = LruCache()
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        vals = list(cache.values())
        assert 1 in vals
        assert 2 in vals
        assert 3 in vals
        assert len(vals) == 3

    def test_on_evict_called(self):
        evicted = []

        def on_evict(value):
            evicted.append(value)

        cache = LruCache(max_size=2, on_evict=on_evict)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        assert len(evicted) == 1
        assert evicted[0] == 1

    def test_on_evict_called_on_delete(self):
        evicted = []

        def on_evict(value):
            evicted.append(value)

        cache = LruCache(max_size=10, on_evict=on_evict)
        cache.set("key", "value")
        cache.delete("key")
        assert evicted == ["value"]

    def test_on_evict_called_on_clear(self):
        evicted = []

        def on_evict(value):
            evicted.append(value)

        cache = LruCache(max_size=10, on_evict=on_evict)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.clear()
        assert 1 in evicted
        assert 2 in evicted
        assert len(evicted) == 2

    def test_on_evict_error_does_not_crash(self):
        def on_evict(value):
            raise RuntimeError("evict error")

        cache = LruCache(max_size=2, on_evict=on_evict)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)
        assert len(cache) == 2

    def test_delete_with_evict_error_does_not_crash(self):
        def on_evict(value):
            raise RuntimeError("evict error")

        cache = LruCache(max_size=10, on_evict=on_evict)
        cache.set("key", "value")
        cache.delete("key")
        assert len(cache) == 0

    def test_many_operations(self):
        cache = LruCache(max_size=100)
        for i in range(200):
            cache.set(f"key{i}", i)
        assert len(cache) == 100
        assert cache.get("key0") is None
        assert cache.get("key199") == 199
