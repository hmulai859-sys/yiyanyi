"""翻译器接口。"""
from __future__ import annotations

from typing import Protocol


class Translator(Protocol):
    """在线翻译器。所有提供商都实现此接口。"""
    name: str

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """翻译单段文本。source_lang/target_lang 用 'auto'/'zh'/'en' 等简码。"""
        ...

    def translate_batch(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        """批量翻译；默认逐条调用 translate()，子类可覆盖以合并请求省 token。"""
        ...
