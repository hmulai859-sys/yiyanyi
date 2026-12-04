"""配置数据模型。"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

_BOOL_FIELDS = frozenset({"floating_button_enabled"})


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
    settings_hotkey: str = "Ctrl+Alt+S"
    capture_mode: str = "active_window"   # active_window | region | fullscreen
    floating_button_enabled: bool = True
    floating_button_pos: str = ""

    @classmethod
    def _json_fields(cls) -> tuple[str, ...]:
        return tuple(f.name for f in fields(cls) if f.name != "api_key")

    def to_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self._json_fields()}

    @classmethod
    def from_dict(cls, d: dict) -> "AppConfig":
        known = cls._json_fields()
        if not isinstance(d, dict):
            raise ValueError("配置必须是 JSON 对象。")
        values = {k: v for k, v in d.items() if k in known}
        for k, v in values.items():
            if k in _BOOL_FIELDS:
                if not isinstance(v, bool):
                    raise ValueError(f"配置项 {k} 应为布尔值。")
            elif not isinstance(v, str):
                raise ValueError(f"配置项 {k} 应为字符串。")
        return cls(**values)
