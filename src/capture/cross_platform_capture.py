"""MSS 捕获可见屏幕；只在操作发生时访问显示服务。"""
from __future__ import annotations

import os
import sys

from src.capture.base import CaptureBackend
from src.models.types import CapturedImage, Rect


class CrossPlatformCaptureBackend(CaptureBackend):
    name = "mss"

    def _grab(self, requested: Rect | None) -> CapturedImage:
        if sys.platform.startswith('linux') and os.getenv('XDG_SESSION_TYPE', '').lower() == 'wayland':
            raise RuntimeError('当前截图后端需要 X11；请登录 Xorg 会话后重试。')
        try:
            import mss
            from mss.tools import to_png
        except ImportError:
            raise RuntimeError("截图需要 mss，请安装应用的运行依赖。") from None
        if requested and min(requested.width, requested.height) <= 0:
            raise ValueError("截图区域宽高必须大于零。")
        try:
            with (mss.MSS() if hasattr(mss, 'MSS') else mss.mss()) as display:
                all_screens = display.monitors[0]
                desktop = Rect(*(all_screens[k] for k in ('left', 'top', 'width', 'height')))
                r = requested or desktop
                x, y = max(r.x, desktop.x), max(r.y, desktop.y)
                right = min(r.x + r.width, desktop.x + desktop.width)
                bottom = min(r.y + r.height, desktop.y + desktop.height)
                if right <= x or bottom <= y:
                    raise ValueError("所选区域不在屏幕内。")
                rect = Rect(x, y, right - x, bottom - y)
                shot = display.grab((x, y, right, bottom))
                return CapturedImage(to_png(shot.rgb, shot.size), shot.width, shot.height, rect)
        except mss.exception.ScreenShotError:
            raise RuntimeError("无法截图；请确认已解锁桌面、退出屏保，并检查录屏权限或 X11 显示服务。") from None

    def capture_rect(self, rect: Rect) -> CapturedImage:
        return self._grab(rect)

    def capture_fullscreen(self) -> CapturedImage:
        return self._grab(None)

    def capture_active_window(self) -> CapturedImage:
        return self.capture_rect(self._window_rect(None))

    def capture_window(self, hwnd: int) -> CapturedImage:
        if not hwnd:
            raise ValueError("窗口句柄无效。")
        return self.capture_rect(self._window_rect(hwnd))

    def _window_rect(self, hwnd: int | None) -> Rect:
        if sys.platform == 'darwin':
            try:
                import Quartz as q
            except ImportError:
                raise RuntimeError("macOS 活动窗口捕获需要 pyobjc-framework-Quartz。") from None
            windows = q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID)
            for w in windows or []:
                if ((hwnd is None and w.get(q.kCGWindowLayer) == 0) or
                        (hwnd is not None and w[q.kCGWindowNumber] == hwnd)):
                    bounds = w[q.kCGWindowBounds]
                    return Rect(*(round(bounds[k]) for k in ('X', 'Y', 'Width', 'Height')))
            raise RuntimeError("未找到可捕获的窗口，请尝试框选区域。")
        try:
            from Xlib import X, display
            connection = display.Display()
            try:
                root = connection.screen().root
                if hwnd is None:
                    value = root.get_full_property(connection.intern_atom('_NET_ACTIVE_WINDOW'), X.AnyPropertyType)
                    if value is None or not len(value.value) or not value.value[0]:
                        raise RuntimeError("桌面未报告活动窗口。")
                    hwnd = int(value.value[0])
                window = connection.create_resource_object('window', hwnd)
                geometry = window.get_geometry()
                pos = root.translate_coords(window, 0, 0)
                return Rect(pos.x, pos.y, geometry.width, geometry.height)
            finally:
                connection.close()
        except Exception:
            raise RuntimeError("无法读取活动窗口；需要支持 EWMH 的 X11 会话。可改用框选区域。") from None
