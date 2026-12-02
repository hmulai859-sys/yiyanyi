"""透明置顶、鼠标穿透覆盖层接口与 PySide6 实现。"""
from __future__ import annotations

import ctypes
import sys
from typing import Any, Protocol

from src.models.types import Rect, TranslatedBlock

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

try:
    from PySide6.QtCore import QRect, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
    from PySide6.QtWidgets import QApplication, QWidget

    _PYSIDE6_AVAILABLE = True
except ImportError:  # pragma: no cover - 无 Qt 环境下保持模块可导入
    _PYSIDE6_AVAILABLE = False
    QWidget = object  # type: ignore[misc, assignment]


class OverlayRenderer(Protocol):
    """透明、置顶、鼠标穿透的覆盖层。"""

    def show(self) -> None:
        """显示覆盖层。"""
        ...

    def hide(self) -> None:
        """隐藏覆盖层。"""
        ...

    def clear(self) -> None:
        """清空已绘制内容。"""
        ...

    def set_target_rect(self, rect: Rect) -> None:
        """把覆盖层窗口定位到目标区域（通常等于捕获区域）。"""
        ...

    def render(self, blocks: list[TranslatedBlock]) -> None:
        """按块坐标绘制译文。"""
        ...


def apply_win32_click_through(hwnd: int, user32: Any | None = None) -> bool:
    """在 Windows 上为窗口叠加 WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE。"""
    if not hwnd:
        return False
    if user32 is None:
        if sys.platform != "win32":
            return False
        user32 = ctypes.windll.user32

    get_long = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
    set_long = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
    style = int(get_long(int(hwnd), GWL_EXSTYLE))
    new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
    set_long(int(hwnd), GWL_EXSTYLE, new_style)
    return True


def coordinate_scale_for_platform(dpr: float = 1.0, platform: str | None = None) -> float:
    """按平台返回捕获坐标与 Qt 逻辑屏幕坐标之间的缩放系数。

    - macOS (darwin)：mss 与 Quartz 窗口 bounds 均为 nominal resolution（点），直接对应 Qt 逻辑坐标，返回 1.0。
    - Windows / Linux X11：捕获返回物理像素，按屏幕 DPR 换算。
    """
    plat = sys.platform if platform is None else platform
    if plat == "darwin":
        return 1.0
    return dpr if dpr and dpr > 0 else 1.0


def physical_to_logical_rect(rect: Rect, dpr: float = 1.0) -> tuple[int, int, int, int]:
    """将捕获屏幕坐标转换为 Qt 逻辑坐标 (x, y, width, height)。"""
    scale = dpr if dpr and dpr > 0 else 1.0
    return (
        int(round(rect.x / scale)),
        int(round(rect.y / scale)),
        max(1, int(round(rect.width / scale))),
        max(1, int(round(rect.height / scale))),
    )


def compute_local_rect(
    block_rect: Rect,
    origin_rect: Rect | None,
    dpr: float = 1.0,
) -> tuple[float, float, float, float]:
    """将捕获屏幕坐标的译文块转换为相对覆盖层窗口的逻辑坐标。"""
    scale = dpr if dpr and dpr > 0 else 1.0
    origin_x = origin_rect.x if origin_rect is not None else 0
    origin_y = origin_rect.y if origin_rect is not None else 0
    return (
        (block_rect.x - origin_x) / scale,
        (block_rect.y - origin_y) / scale,
        max(1.0, block_rect.width / scale),
        max(1.0, block_rect.height / scale),
    )


class QtOverlayWindow(QWidget):  # type: ignore[misc]
    """基于 PySide6 的透明、置顶、鼠标穿透译文覆盖层。"""

    def __init__(self, parent: Any | None = None) -> None:
        if not _PYSIDE6_AVAILABLE:
            raise RuntimeError("未安装 PySide6，无法创建覆盖层窗口。")
        super().__init__(parent)
        self._target_rect: Rect | None = None
        self._blocks: list[TranslatedBlock] = []
        self._click_through_applied = False

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        if hasattr(Qt.WindowType, "WindowTransparentForInput"):
            flags |= Qt.WindowType.WindowTransparentForInput
        if hasattr(Qt.WindowType, "WindowDoesNotAcceptFocus"):
            flags |= Qt.WindowType.WindowDoesNotAcceptFocus
        self.setWindowFlags(flags)

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def _current_dpr(self) -> float:
        screen = self.screen() or (QApplication.primaryScreen() if QApplication.instance() else None)
        raw_dpr = float(screen.devicePixelRatio()) if screen is not None else float(self.devicePixelRatioF() or 1.0)
        return coordinate_scale_for_platform(raw_dpr)

    def _ensure_click_through(self) -> None:
        if sys.platform == "win32" and not self._click_through_applied:
            try:
                hwnd = int(self.winId())
                self._click_through_applied = apply_win32_click_through(hwnd)
            except Exception:
                self._click_through_applied = False

    def showEvent(self, event: Any) -> None:  # noqa: N802
        super().showEvent(event)
        self._ensure_click_through()

    def show(self) -> None:
        super().show()
        self._ensure_click_through()
        self.raise_()
        self.update()

    def hide(self) -> None:
        super().hide()

    def clear(self) -> None:
        self._blocks = []
        self.update()

    def set_target_rect(self, rect: Rect) -> None:
        self._target_rect = rect
        dpr = self._current_dpr()
        x, y, w, h = physical_to_logical_rect(rect, dpr=dpr)
        self.setGeometry(QRect(x, y, w, h))
        self.update()

    def render(self, blocks: list[TranslatedBlock]) -> None:
        self._blocks = list(blocks)
        self.update()

    @staticmethod
    def _select_font(text: str, width: float, height: float) -> QFont:
        font = QFont("Microsoft YaHei UI")
        max_px = max(10, min(28, int(height * 0.72))) if height > 0 else 14
        min_px = 9
        target_w = max(8.0, width - 8.0)
        target_h = max(8.0, height - 4.0)
        for px in range(max_px, min_px - 1, -1):
            font.setPixelSize(px)
            metrics = QFontMetricsF(font)
            bounds = metrics.boundingRect(
                QRectF(0.0, 0.0, target_w, 10000.0),
                int(Qt.TextFlag.TextWordWrap),
                text,
            )
            if bounds.height() <= target_h:
                return font
        font.setPixelSize(min_px)
        return font

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        if not self._blocks:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        dpr = self._current_dpr()
        bg_color = QColor(18, 20, 26, 215)
        border_pen = QPen(QColor(255, 255, 255, 48), 1.0)
        text_color = QColor(248, 250, 252, 245)

        for block in self._blocks:
            text = (block.translated_text or "").strip()
            if not text:
                continue
            lx, ly, lw, lh = compute_local_rect(block.rect, self._target_rect, dpr=dpr)
            pad_x = 4.0
            pad_y = 2.0
            box = QRectF(lx - pad_x, ly - pad_y, lw + pad_x * 2, lh + pad_y * 2)

            painter.setPen(border_pen)
            painter.setBrush(bg_color)
            painter.drawRoundedRect(box, 4.0, 4.0)

            font = self._select_font(text, box.width(), box.height())
            painter.setFont(font)
            painter.setPen(text_color)
            text_rect = box.adjusted(4.0, 2.0, -4.0, -2.0)
            painter.drawText(
                text_rect,
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                text,
            )

        painter.end()
