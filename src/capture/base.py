"""截屏后端接口。"""
from __future__ import annotations

from typing import Protocol

from src.models.types import CapturedImage, Rect


class CaptureBackend(Protocol):
    """截屏后端。所有坐标使用屏幕坐标系。"""
    name: str

    def capture_rect(self, rect: Rect) -> CapturedImage:
        """按屏幕坐标矩形截屏。"""
        ...

    def capture_fullscreen(self) -> CapturedImage:
        """截取整个虚拟桌面（含副屏）。"""
        ...

    def capture_window(self, hwnd: int) -> CapturedImage:
        """按窗口句柄截屏（返回该窗口区域内容）。"""
        ...

    def capture_active_window(self) -> CapturedImage:
        """截取当前前台活动窗口。"""
        ...
