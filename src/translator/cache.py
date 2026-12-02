"""每个翻译器实例独享的内存 LRU；不将原文或译文写入磁盘。"""
from __future__ import annotations

from collections import OrderedDict
import threading
import time


class TranslationCache:
    def __init__(self, max_entries: int = 2000, ttl_s: float = 3600):
        if max_entries < 0 or ttl_s < 0:
            raise ValueError('缓存容量和时效不得为负。')
        self.max_entries = max_entries
        self.ttl_s = ttl_s
        self._data: OrderedDict[tuple[str, str, str], tuple[str, float]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, text: str, source: str, target: str) -> str | None:
        key = source, target, text
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, added = entry
            if self.ttl_s and time.monotonic() - added >= self.ttl_s:
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return value

    def put(self, text: str, value: str, source: str, target: str) -> None:
        key = source, target, text
        with self._lock:
            self._data[key] = (value, time.monotonic())
            self._data.move_to_end(key)
            if len(self._data) > self.max_entries:
                self._data.popitem(last=False)
