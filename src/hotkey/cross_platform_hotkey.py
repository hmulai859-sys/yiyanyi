"""非 Windows 全局热键。未注册时不打开键盘监听器。"""
from __future__ import annotations

import os
import sys
from typing import Callable

from src.hotkey.base import HotkeyManager
from src.models.types import Hotkey


class CrossPlatformHotkeyManager(HotkeyManager):
    def __init__(self) -> None:
        self._listeners = {}

    def register(self, hotkey: Hotkey, callback: Callable[[], None], *, hotkey_id: int = 1) -> None:
        if sys.platform.startswith('linux') and os.getenv('XDG_SESSION_TYPE', '').lower() == 'wayland':
            raise RuntimeError('Wayland 限制全局热键，请使用托盘开关或登录 Xorg 会话。')
        if hotkey in self._listeners:
            raise ValueError("该热键已注册。")
        aliases = {'win': 'cmd', 'pageup': 'page_up', 'pagedown': 'page_down'}
        keys = [f'<{aliases.get(k, k)}>' for k in hotkey.modifiers]
        key = hotkey.key
        keys.append(key if len(key) == 1 else f'<{aliases.get(key, key)}>')
        try:
            from pynput import keyboard
            if not getattr(keyboard.Listener, 'IS_TRUSTED', True):
                raise RuntimeError("无辅助功能权限。")
            listener = keyboard.GlobalHotKeys({'+'.join(keys): callback})
            listener.start()
        except (ImportError, OSError, RuntimeError, ValueError):
            raise RuntimeError("全局快捷键不可用；请检查 pynput、X11 或 macOS 辅助功能权限。") from None
        self._listeners[hotkey] = listener

    def unregister(self, hotkey: Hotkey) -> None:
        listener = self._listeners.pop(hotkey, None)
        if listener is not None:
            listener.stop()

    def unregister_all(self) -> None:
        for key in list(self._listeners):
            self.unregister(key)
