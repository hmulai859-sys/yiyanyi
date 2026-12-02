"""翻译器注册表：把 provider 名称映射到工厂，实现可插拔。"""
from __future__ import annotations

from typing import Callable

from src.config.schema import AppConfig
from src.translator.base import Translator
from src.translator.openai_compat import OpenAICompatibleTranslator


TranslatorFactory = Callable[[AppConfig], Translator]


class TranslatorRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, TranslatorFactory] = {}

    def register(self, name: str, factory: TranslatorFactory) -> None:
        self._factories[name] = factory

    def get(self, name: str, cfg: AppConfig) -> Translator:
        if name not in self._factories:
            raise KeyError(f"未注册的翻译器：{name}")
        return self._factories[name](cfg)


_default_registry = TranslatorRegistry()
for _name in ('deepseek', 'openai_compat', 'openai', 'custom'):
    _default_registry.register(_name, OpenAICompatibleTranslator)


def get_default_registry() -> TranslatorRegistry:
    return _default_registry
