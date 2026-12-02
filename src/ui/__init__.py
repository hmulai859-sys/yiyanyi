"""UI 组件包：中文设置面板与系统托盘。"""
from __future__ import annotations

from src.ui.settings_dialog import SettingsDialog, validate_and_build_config
from src.ui.tray import StatusNotifier, TrayController

__all__ = [
    "SettingsDialog",
    "StatusNotifier",
    "TrayController",
    "validate_and_build_config",
]
