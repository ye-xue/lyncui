from collections import OrderedDict
from typing import Callable, Generic, Optional, TypeVar

from ..core.logger import logger

K = TypeVar("K")
V = TypeVar("V")


class LruCache(Generic[K, V]):
    """LRU 缓存

    当缓存条目数超过 max_size 时，自动淘汰最久未使用的条目。
    淘汰或删除时调用 on_evict(value) 释放资源。

    Example:
        >>> cache = LruCache[str, SomeObj](max_size=64, on_evict=lambda v: free(v))
        >>> cache['key1'] = obj1
        >>> obj = cache.get('key1')
        >>> len(cache)
        1
        >>> 'key1' in cache
        True
        >>> cache.delete('key1')
        >>> cache.clear()
    """

    def __init__(self, max_size: int = 64, on_evict: Optional[Callable[[V], None]] = None):
        self._max_size = max(1, max_size)
        self._on_evict = on_evict
        self._data: OrderedDict[K, V] = OrderedDict()

    def get(self, key: K, default: Optional[V] = None) -> Optional[V]:
        """获取缓存条目，标记为最近使用"""
        if key in self._data:
            self._data.move_to_end(key)
            return self._data[key]
        return default

    def set(self, key: K, value: V):
        """设置缓存条目，触发 LRU 淘汰"""
        if key in self._data:
            self._data.move_to_end(key)
            self._data[key] = value
            return
        self._data[key] = value
        self._evict()

    def delete(self, key: K):
        """删除缓存条目，释放资源"""
        if key in self._data:
            value = self._data.pop(key)
            if self._on_evict:
                try:
                    self._on_evict(value)
                except Exception:
                    logger.exception("LRU 缓存 on_evict 回调执行失败（delete）")

    def clear(self):
        """清空所有缓存条目"""
        if self._on_evict:
            for value in self._data.values():
                try:
                    self._on_evict(value)
                except Exception:
                    logger.exception("LRU 缓存 on_evict 回调执行失败（clear）")
        self._data.clear()

    def __contains__(self, key: K) -> bool:
        return key in self._data

    def __len__(self) -> int:
        return len(self._data)

    def __setitem__(self, key: K, value: V):
        self.set(key, value)

    def __getitem__(self, key: K) -> V:
        if key not in self._data:
            raise KeyError(key)
        self._data.move_to_end(key)
        return self._data[key]

    def values(self):
        """返回所有缓存值"""
        return self._data.values()

    def _evict(self):
        while len(self._data) > self._max_size:
            key, value = self._data.popitem(last=False)
            if self._on_evict:
                try:
                    self._on_evict(value)
                except Exception:
                    logger.exception("LRU 缓存 on_evict 回调执行失败（evict）")
