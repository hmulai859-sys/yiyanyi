"""离线 Mock 翻译器：无 key 时跑通全链路、测试用。

确定性输出：命中内置小词典则替换，否则加前缀「[译]」。绝不联网。
"""

from __future__ import annotations

import time
from typing import Dict, List

from .base import TranslationResult, Translator

# 内置英文→中文小词典，仅用于演示/测试确定性。
_DICT: Dict[str, str] = {
    "hello": "你好",
    "world": "世界",
    "this": "这",
    "is": "是",
    "a": "一个",
    "test": "测试",
    "second": "第二",
    "paragraph": "段落",
    "你好": "hello",
    "世界": "world",
}


class MockTranslator(Translator):
    name = "mock"

    def __init__(
        self,
        source: str = "auto",
        target: str = "zh-CN",
        prefix: str = "[译]",
        dictionary: Dict[str, str] | None = None,
    ):
        super().__init__(source=source, target=target)
        self.prefix = prefix
        self.dictionary = dictionary if dictionary is not None else _DICT

    def translate(
        self, texts: List[str], source: str = "auto", target: str = "zh-CN"
    ) -> TranslationResult:
        start = time.monotonic()
        out = [self._translate_one(t) for t in texts]
        return TranslationResult(
            texts=out,
            ok=True,
            cached=False,
            engine=self.name,
            latency_ms=(time.monotonic() - start) * 1000.0,
        )

    def _translate_one(self, text: str) -> str:
        if not text.strip():
            return text
        # 整句/整词精确命中优先
        lowered = text.strip().lower()
        if lowered in self.dictionary:
            return self.dictionary[lowered]
        # 逐词替换，保留标点
        words = text.split(" ")
        mapped = [self.dictionary.get(w.strip().lower(), w) for w in words]
        joined = " ".join(mapped)
        if joined == text:
            return f"{self.prefix}{text}"
        return joined
