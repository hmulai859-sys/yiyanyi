"""RegisterHotKey 和消息泵位于同一线程，注册冲突会报告给调用者。"""
from __future__ import annotations

from concurrent.futures import Future
import logging
import sys
import threading
from typing import Callable

from src.hotkey.base import HotkeyManager
from src.models.types import Hotkey

_MOD = {'alt': 1, 'ctrl': 2, 'shift': 4, 'win': 8}
_VK = dict(space=32, tab=9, enter=13, esc=27, home=36, end=35, insert=45,
           delete=46, left=37, up=38, right=39, down=40, pageup=33, pagedown=34, backspace=8)
_VK.update({f'f{i}': 111 + i for i in range(1, 25)})


class Win32HotkeyManager(HotkeyManager):
    def __init__(self) -> None:
        self._threads: dict[Hotkey, tuple[int, threading.Thread]] = {}

    def register(self, hotkey: Hotkey, callback: Callable[[], None], *, hotkey_id: int = 1) -> None:
        if sys.platform != 'win32':
            raise RuntimeError("Win32 快捷键仅适用于 Windows。")
        if hotkey in self._threads:
            raise ValueError("该热键已注册。")
        import ctypes
        from ctypes import wintypes

        ready: Future[int] = Future()
        key = hotkey.key
        vk = ord(key.upper()) if len(key) == 1 else _VK[key]
        modifiers = sum(_MOD[m] for m in hotkey.modifiers) | 0x4000  # MOD_NOREPEAT

        def pump():
            user = ctypes.windll.user32
            msg = wintypes.MSG()
            try:
                # 强制创建线程消息队列；随后调用方可安全 PostThreadMessage。
                user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
                if not user.RegisterHotKey(None, hotkey_id, modifiers, vk):
                    raise RuntimeError("无法注册热键；可能已被其他应用占用。")
                ready.set_result(ctypes.windll.kernel32.GetCurrentThreadId())
                try:
                    while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                        if msg.message == 0x0312 and msg.wParam == hotkey_id:  # WM_HOTKEY
                            try:
                                callback()
                            except Exception:
                                logging.getLogger(__name__).warning("快捷键回调失败。")
                finally:
                    user.UnregisterHotKey(None, hotkey_id)
            except Exception as exc:
                if not ready.done():
                    ready.set_exception(exc)

        thread = threading.Thread(target=pump, name='screen-translation-hotkey', daemon=True)
        thread.start()
        thread_id = ready.result()
        self._threads[hotkey] = (thread_id, thread)

    def unregister(self, hotkey: Hotkey) -> None:
        registration = self._threads.get(hotkey)
        if registration is None:
            return
        import ctypes
        thread_id, thread = registration
        if thread.is_alive():
            if not ctypes.windll.user32.PostThreadMessageW(thread_id, 0x0012, 0, 0):  # WM_QUIT
                raise RuntimeError("无法注销全局热键。")
            if threading.current_thread() is not thread:
                thread.join(timeout=2)
                if thread.is_alive():
                    raise RuntimeError("等待热键线程退出超时。")
        del self._threads[hotkey]

    def unregister_all(self) -> None:
        for key in list(self._threads):
            self.unregister(key)
