"""全局热键管理器接口。"""
from __future__ import annotations

from typing import Callable, Protocol

from src.models.types import Hotkey


class HotkeyManager(Protocol):
    def register(self, hotkey: Hotkey, callback: Callable[[], None], *, hotkey_id: int = 1) -> None:
        """注册全局热键；触发时回调（可能在非主线程）。"""
        ...

    def unregister(self, hotkey: Hotkey) -> None:
        """注销指定热键。"""
        ...

    def unregister_all(self) -> None:
        """注销全部热键。"""
        ...
