"""使用 Win32 获取窗口可见边界，使用 MSS 捕获此处的桌面像素。"""
from __future__ import annotations

import sys

from src.capture.cross_platform_capture import CrossPlatformCaptureBackend
from src.models.types import Rect


class Win32CaptureBackend(CrossPlatformCaptureBackend):
    name = "win32"

    def _window_rect(self, hwnd: int | None) -> Rect:
        if sys.platform != 'win32':
            raise RuntimeError("Win32 截图仅适用于 Windows。")
        import ctypes
        from ctypes import wintypes

        user = ctypes.windll.user32
        user.GetForegroundWindow.restype = wintypes.HWND
        handle = wintypes.HWND(hwnd or user.GetForegroundWindow())
        bounds = wintypes.RECT()
        if not handle or user.IsIconic(handle):
            raise RuntimeError("窗口已最小化或不是可见窗口。")
        # DWM 返回物理像素，不包含 Win10/11 窗口矩形外沿的不可见拖动边框。
        result = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            handle, 9, ctypes.byref(bounds), ctypes.sizeof(bounds))
        if result and not user.GetWindowRect(handle, ctypes.byref(bounds)):
            raise RuntimeError("无法读取活动窗口边界。")
        return Rect(bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top)
