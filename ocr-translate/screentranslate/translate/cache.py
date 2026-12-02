"""翻译缓存：按文本内容哈希去重，同一屏幕/文本不重复请求，省费用与延迟。

key = sha256(source || target || text)。TTL + LRU 上限，线程安全。
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from typing import Optional


class TranslationCache:
    """按单行文本粒度缓存译文（整屏文本不变时，全部命中，零请求）。"""

    def __init__(self, max_entries: int = 2000, ttl_s: float = 3600.0):
        self.max_entries = max_entries
        self.ttl_s = ttl_s
        self._data: "OrderedDict[str, tuple]" = OrderedDict()  # key -> (value, expiry)
        self._lock = threading.Lock()

    @staticmethod
    def cache_key(text: str, source: str = "auto", target: str = "zh-CN") -> str:
        raw = f"{source}\x00{target}\x00{text}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def get(self, text: str, source: str = "auto", target: str = "zh-CN") -> Optional[str]:
        key = self.cache_key(text, source, target)
        now = time.monotonic()
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, expiry = entry
            if expiry is not None and expiry <= now:
                self._data.pop(key, None)
                return None
            # 命中即刷新到末尾（LRU）
            self._data.move_to_end(key)
            return value

    def put(self, text: str, value: str, source: str = "auto", target: str = "zh-CN") -> None:
        key = self.cache_key(text, source, target)
        expiry = time.monotonic() + self.ttl_s if self.ttl_s and self.ttl_s > 0 else None
        with self._lock:
            self._data[key] = (value, expiry)
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)
