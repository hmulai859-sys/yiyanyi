"""配置数据模型。"""
from __future__ import annotations

from dataclasses import dataclass, field, fields


@dataclass
class AppConfig:
    translator_provider: str = "deepseek"
    api_base: str = "https://api.deepseek.com"
    api_key: str = field(default="", repr=False)
    model: str = "deepseek-chat"
    source_lang: str = "auto"
    target_lang: str = "zh"
    ocr_backend: str = "windows"          # windows（其他平台自动选 Tesseract）| paddle | tesseract
    hotkey: str = "Ctrl+Alt+T"
    capture_mode: str = "active_window"   # active_window | region | fullscreen

    @classmethod
    def _json_fields(cls) -> tuple[str, ...]:
        return tuple(f.name for f in fields(cls) if f.name != "api_key")

    def to_dict(self) -> dict[str, str]:
        return {name: getattr(self, name) for name in self._json_fields()}

    @classmethod
    def from_dict(cls, d: dict) -> "AppConfig":
        known = cls._json_fields()
        if not isinstance(d, dict):
            raise ValueError("配置必须是 JSON 对象。")
        values = {k: v for k, v in d.items() if k in known}
        if not all(isinstance(v, str) for v in values.values()):
            raise ValueError("配置项应为字符串。")
        return cls(**values)
