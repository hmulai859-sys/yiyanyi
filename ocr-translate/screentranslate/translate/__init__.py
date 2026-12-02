"""翻译模块：可插拔 Translator 接口 + 实现 + 缓存。"""

from .base import TranslationResult, Translator
from .cache import TranslationCache
from .mock import MockTranslator

__all__ = [
    "Translator",
    "TranslationResult",
    "TranslationCache",
    "MockTranslator",
]

try:  # pragma: no cover - 依赖可选（仅标准库 urllib，一般都会成功）
    from .deepseek import DeepSeekTranslator

    __all__.append("DeepSeekTranslator")
except Exception:  # noqa: BLE001
    DeepSeekTranslator = None  # type: ignore


def create_translator(name: str, **kwargs) -> Translator:
    """按名称创建翻译器。name: deepseek | mock。"""
    n = (name or "mock").lower()
    if n == "mock":
        return MockTranslator(**kwargs)
    if n == "deepseek":
        if DeepSeekTranslator is None:
            raise RuntimeError("DeepSeekTranslator 加载失败。")
        return DeepSeekTranslator(**kwargs)
    raise ValueError(f"未知翻译引擎：{name!r}（可选 deepseek/mock）")
