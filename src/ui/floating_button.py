"""可拖动悬浮翻译按钮：单击触发翻译、拖动调整位置、右键打开菜单。"""
from __future__ import annotations

from typing import Any, Callable

BUTTON_SIZE = 56
DEFAULT_MARGIN = 32
DEFAULT_DRAG_THRESHOLD = 4

try:
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtGui import QColor, QContextMenuEvent, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
    from PySide6.QtWidgets import QApplication, QMenu, QWidget

    _PYSIDE6_AVAILABLE = True
except ImportError:  # pragma: no cover - 无 Qt 环境下保持模块可导入
    _PYSIDE6_AVAILABLE = False
    QWidget = object  # type: ignore[misc, assignment]


class FloatingButton(QWidget):  # type: ignore[misc]
    """置顶圆形悬浮按钮，不直接读写配置，全部交互通过回调注入。"""

    def __init__(
        self,
        on_click: Callable[[], None] | None = None,
        on_hide: Callable[[], None] | None = None,
        on_open_settings: Callable[[], None] | None = None,
        on_position_changed: Callable[[int, int], None] | None = None,
        initial_position: tuple[int, int] | None = None,
        *,
        drag_threshold: int = DEFAULT_DRAG_THRESHOLD,
        parent: Any | None = None,
    ) -> None:
        if not _PYSIDE6_AVAILABLE:
            raise RuntimeError("未安装 PySide6，无法创建悬浮窗按钮。")
        super().__init__(parent)

        self._on_click = on_click
        self._on_hide = on_hide
        self._on_open_settings = on_open_settings
        self._on_position_changed = on_position_changed
        self._drag_threshold = max(1, int(drag_threshold))

        self._busy = False
        self._hovered = False
        self._pressing = False
        self._dragging = False
        self._press_global_pos = QPoint()
        self._drag_offset = QPoint()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(BUTTON_SIZE, BUTTON_SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("点击翻译（按住拖动位置，右键更多选项）")

        if initial_position is not None:
            self.move_to(initial_position[0], initial_position[1])
        else:
            self._move_to_default_corner()

    @property
    def is_busy(self) -> bool:
        return self._busy

    def set_busy(self, busy: bool) -> None:
        """切换翻译中状态：置灰并禁用点击，完成后恢复。"""
        new_busy = bool(busy)
        if self._busy == new_busy:
            return
        self._busy = new_busy
        if new_busy:
            self.setCursor(Qt.CursorShape.BusyCursor)
            self.setToolTip("正在翻译中…")
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip("点击翻译（按住拖动位置，右键更多选项）")
        self.update()

    def current_position(self) -> tuple[int, int]:
        """返回当前窗口左上角屏幕坐标 (x, y)。"""
        pos = self.pos()
        return (int(pos.x()), int(pos.y()))

    def move_to(self, x: int, y: int) -> None:
        """移动悬浮窗到指定屏幕坐标。"""
        self.move(int(x), int(y))

    def _move_to_default_corner(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - DEFAULT_MARGIN + 1
        y = avail.bottom() - self.height() - DEFAULT_MARGIN + 1
        self.move(x, y)

    def _handle_hide(self) -> None:
        self.hide()
        if self._on_hide is not None:
            self._on_hide()

    def _handle_open_settings(self) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    def _build_context_menu(self) -> QMenu:
        menu = QMenu(self)
        hide_action = menu.addAction("隐藏悬浮窗")
        hide_action.triggered.connect(self._handle_hide)
        settings_action = menu.addAction("打开设置")
        settings_action.triggered.connect(self._handle_open_settings)
        return menu

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = self._build_context_menu()
        menu.exec(event.globalPos())
        event.accept()

    def enterEvent(self, event: Any) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: Any) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressing = True
            self._dragging = False
            self._press_global_pos = event.globalPosition().toPoint()
            self._drag_offset = self._press_global_pos - self.pos()
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pressing and (event.buttons() & Qt.MouseButton.LeftButton):
            current_global = event.globalPosition().toPoint()
            delta = current_global - self._press_global_pos
            if not self._dragging:
                dist_sq = delta.x() * delta.x() + delta.y() * delta.y()
                if dist_sq > self._drag_threshold * self._drag_threshold:
                    self._dragging = True
            if self._dragging:
                new_pos = current_global - self._drag_offset
                self.move(new_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pressing:
            was_dragging = self._dragging
            self._pressing = False
            self._dragging = False
            self.update()
            if was_dragging:
                if self._on_position_changed is not None:
                    x, y = self.current_position()
                    self._on_position_changed(x, y)
            elif not self._busy and self._on_click is not None:
                self._on_click()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect: QRect = self.rect().adjusted(3, 3, -3, -3)

        # 轻微外圈阴影，保证在深浅背景下都清晰可辨
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 23, 42, 48))
        painter.drawEllipse(rect.adjusted(0, 2, 0, 2))

        if self._busy:
            bg = QColor(148, 163, 184, 235)
            border = QColor(226, 232, 240, 200)
            fg = QColor(248, 250, 252)
        elif self._pressing and not self._dragging:
            bg = QColor(30, 64, 175, 245)
            border = QColor(191, 219, 254, 230)
            fg = QColor(255, 255, 255)
        elif self._hovered:
            bg = QColor(29, 78, 216, 245)
            border = QColor(219, 234, 254, 230)
            fg = QColor(255, 255, 255)
        else:
            bg = QColor(37, 99, 235, 235)
            border = QColor(255, 255, 255, 190)
            fg = QColor(255, 255, 255)

        painter.setPen(QPen(border, 1.5))
        painter.setBrush(bg)
        painter.drawEllipse(rect)

        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(24)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(fg)
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), "…" if self._busy else "译")
        painter.end()
