"""接口签名一致性冒烟测试：确认各桩模块可导入、默认配置正确。"""
from __future__ import annotations

import importlib

MODULES = [
    "src.models.types",
    "src.capture.base",
    "src.capture.win32_capture",
    "src.ocr.base",
    "src.ocr.windows_ocr",
    "src.ocr.paddle_ocr",
    "src.translator.base",
    "src.translator.openai_compat",
    "src.translator.registry",
    "src.overlay.overlay_window",
    "src.hotkey.base",
    "src.hotkey.win32_hotkey",
    "src.config.schema",
    "src.config.settings",
    "src.app_controller",
]


def test_all_modules_importable() -> None:
    for name in MODULES:
        importlib.import_module(name)


def test_appconfig_defaults() -> None:
    from src.config.schema import AppConfig
    cfg = AppConfig()
    assert cfg.api_base == "https://api.deepseek.com"
    assert cfg.model == "deepseek-chat"
    assert cfg.target_lang == "zh"
    assert cfg.ocr_backend == "windows"


def test_hotkey_parse_roundtrip() -> None:
    from src.models.types import Hotkey
    hk = Hotkey.parse("Ctrl+Alt+T")
    assert hk.modifiers == ("alt", "ctrl")
    assert hk.key == "t"
    assert str(hk) == "Alt+Ctrl+T"
