"""全屏拖拽框选区域组件：返回屏幕物理坐标 Rect。"""
from __future__ import annotations

from typing import Any, Protocol

from src.models.types import Rect

try:
    from PySide6.QtCore import QEventLoop, QPoint, QRect, Qt
    from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
    from PySide6.QtWidgets import QApplication, QWidget

    _PYSIDE6_AVAILABLE = True
except ImportError:  # pragma: no cover - 无 Qt 环境下保持模块可导入
    _PYSIDE6_AVAILABLE = False
    QWidget = object  # type: ignore[misc, assignment]

MIN_SELECTION_SIZE = 4


class RegionSelector(Protocol):
    """区域框选器接口，供主控状态机调用。"""

    def select_region(self) -> Rect | None:
        """在 UI 线程弹出框选层，返回选中的物理屏幕坐标 Rect；取消返回 None。"""
        ...


def normalize_selection_rect(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    origin_x: int = 0,
    origin_y: int = 0,
    dpr: float = 1.0,
    min_size: int = MIN_SELECTION_SIZE,
) -> Rect | None:
    """将拖拽起止逻辑坐标归一化并转换为物理屏幕坐标 Rect。"""
    scale = dpr if dpr and dpr > 0 else 1.0
    left = min(x1, x2)
    top = min(y1, y2)
    width = abs(x2 - x1)
    height = abs(y2 - y1)
    if width < min_size or height < min_size:
        return None

    phys_x = int(round((left + origin_x) * scale))
    phys_y = int(round((top + origin_y) * scale))
    phys_w = max(1, int(round(width * scale)))
    phys_h = max(1, int(round(height * scale)))
    return Rect(x=phys_x, y=phys_y, width=phys_w, height=phys_h)


class QtRegionSelector(QWidget):  # type: ignore[misc]
    """覆盖整个虚拟桌面的半透明拖拽选区窗口。"""

    def __init__(self, parent: Any | None = None) -> None:
        if not _PYSIDE6_AVAILABLE:
            raise RuntimeError("未安装 PySide6，无法创建区域框选窗口。")
        super().__init__(parent)
        self._origin = QPoint(0, 0)
        self._start_pos: QPoint | None = None
        self._current_pos: QPoint | None = None
        self._selected_rect: Rect | None = None
        self._loop: QEventLoop | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

    def _virtual_geometry(self) -> QRect:
        screens = QApplication.screens() if QApplication.instance() else []
        if not screens:
            return QRect(0, 0, 1920, 1080)
        geom = QRect(screens[0].geometry())
        for screen in screens[1:]:
            geom = geom.united(screen.geometry())
        return geom

    def _dpr_for_point(self, global_pt: QPoint) -> float:
        from src.overlay.overlay_window import coordinate_scale_for_platform

        raw_dpr = float(self.devicePixelRatioF() or 1.0)
        if QApplication.instance():
            screen = QApplication.screenAt(global_pt) or QApplication.primaryScreen()
            if screen is not None:
                dpr = float(screen.devicePixelRatio())
                if dpr > 0:
                    raw_dpr = dpr
        return coordinate_scale_for_platform(raw_dpr)

    def _finish(self, rect: Rect | None) -> None:
        self._selected_rect = rect
        self._start_pos = None
        self._current_pos = None
        self.hide()
        if QApplication.instance():
            QApplication.processEvents()
        if self._loop is not None and self._loop.isRunning():
            self._loop.quit()

    def select_region(self) -> Rect | None:
        """阻塞等待用户在屏幕上框选区域，隐藏选区窗口后返回物理坐标 Rect。"""
        geom = self._virtual_geometry()
        self._origin = geom.topLeft()
        self._start_pos = None
        self._current_pos = None
        self._selected_rect = None

        self.setGeometry(geom)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()

        self._loop = QEventLoop(self)
        self._loop.exec()
        self._loop = None
        return self._selected_rect

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton:
            self._finish(None)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self._start_pos = pos
            self._current_pos = pos
            self.update()

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802
        if self._start_pos is not None:
            self._current_pos = (
                event.position().toPoint() if hasattr(event, "position") else event.pos()
            )
            self.update()

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or self._start_pos is None:
            return
        end_pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        center = QPoint(
            (self._start_pos.x() + end_pos.x()) // 2 + self._origin.x(),
            (self._start_pos.y() + end_pos.y()) // 2 + self._origin.y(),
        )
        dpr = self._dpr_for_point(center)
        rect = normalize_selection_rect(
            self._start_pos.x(),
            self._start_pos.y(),
            end_pos.x(),
            end_pos.y(),
            origin_x=self._origin.x(),
            origin_y=self._origin.y(),
            dpr=dpr,
        )
        self._finish(rect)

    def keyPressEvent(self, event: Any) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._finish(None)
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        full_rect = self.rect()
        dim_color = QColor(0, 0, 0, 110)

        if self._start_pos is not None and self._current_pos is not None:
            sel = QRect(self._start_pos, self._current_pos).normalized()
            path = QPainterPath()
            path.addRect(full_rect)
            hole = QPainterPath()
            hole.addRect(sel)
            painter.fillPath(path.subtracted(hole), dim_color)

            painter.setPen(QPen(QColor(56, 189, 248, 255), 2.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(sel)

            label = f"{sel.width()} × {sel.height()}"
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(12)
            painter.setFont(font)
            badge_y = max(8, sel.top() - 24)
            badge_rect = QRect(sel.left(), badge_y, 110, 20)
            painter.fillRect(badge_rect, QColor(15, 23, 42, 220))
            painter.setPen(QColor(248, 250, 252))
            painter.drawText(badge_rect, int(Qt.AlignmentFlag.AlignCenter), label)
        else:
            painter.fillRect(full_rect, dim_color)
            font = QFont("Microsoft YaHei UI")
            font.setPixelSize(15)
            painter.setFont(font)
            hint_rect = QRect(0, 24, full_rect.width(), 32)
            painter.setPen(QColor(248, 250, 252, 235))
            painter.drawText(
                hint_rect,
                int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter),
                "拖动鼠标框选需要翻译的区域，松开确认，按 Esc 或右键取消",
            )

        painter.end()
