"""翻译接口基类与结果类型。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List


@dataclass
class TranslationResult:
    """一批文本的翻译结果，与输入 texts 一一对齐。"""

    texts: List[str]  # 译文（失败时保留原文）
    ok: bool = True
    cached: bool = False
    engine: str = ""
    latency_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "texts": self.texts,
            "ok": self.ok,
            "cached": self.cached,
            "engine": self.engine,
            "latency_ms": round(self.latency_ms, 2),
        }


class Translator(ABC):
    """可插拔翻译器。

    约定：
    - translate 接收整屏的文本列表（一次批量），内部负责上下文拼接，
      返回与输入等长的译文列表（顺序对齐）。
    - 失败时降级：返回原文并置 ok=False，绝不抛异常。
    """

    name: str = "base"

    def __init__(self, source: str = "auto", target: str = "zh-CN"):
        self.source = source
        self.target = target

    @abstractmethod
    def translate(
        self, texts: List[str], source: str = "auto", target: str = "zh-CN"
    ) -> TranslationResult:
        raise NotImplementedError
