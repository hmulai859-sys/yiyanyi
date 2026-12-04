"""系统托盘图标、中文右键菜单与状态气泡提示。"""
from __future__ import annotations

from typing import Any, Callable, Protocol

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMenu, QSystemTrayIcon, QVBoxLayout

    from src.ui.help_dialog import show_help
    from src.ui.ocr_guidance import OcrInstallPanel

    _PYSIDE6_AVAILABLE = True
except ImportError:  # pragma: no cover - 无 Qt 环境下保持模块可导入
    _PYSIDE6_AVAILABLE = False
    QSystemTrayIcon = object  # type: ignore[misc, assignment]

STATE_LABELS: dict[str, str] = {
    "idle": "待机",
    "capturing": "截图中…",
    "ocr": "文字识别中…",
    "translating": "翻译中…",
    "rendering": "显示译文",
}


class StatusNotifier(Protocol):
    """状态反馈接口，供 AppController 更新托盘状态与弹出气泡。"""

    def show_message(self, title: str, message: str, *, is_error: bool = False) -> None:
        """显示状态提示气泡。"""
        ...

    def set_state(self, state: str, active: bool = False) -> None:
        """更新托盘状态与开关菜单文案。"""
        ...


def create_tray_icon(*, active: bool = False, is_error: bool = False) -> Any:
    """动态绘制托盘图标，无需外部图标资源文件。"""
    if not _PYSIDE6_AVAILABLE:
        return None
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    if is_error:
        bg = QColor(220, 38, 38)
    elif active:
        bg = QColor(37, 99, 235)
    else:
        bg = QColor(51, 65, 85)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bg)
    painter.drawRoundedRect(4, 4, 56, 56, 14, 14)

    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(34)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor(255, 255, 255))
    painter.drawText(pixmap.rect(), int(Qt.AlignmentFlag.AlignCenter), "译")
    painter.end()
    return QIcon(pixmap)


class TrayController:
    """系统托盘控制器：管理图标、右键菜单（开启/关闭翻译、显示悬浮窗、设置、使用说明、退出）与状态气泡。"""

    def __init__(
        self,
        on_toggle: Callable[[], None],
        on_settings: Callable[[], None],
        on_quit: Callable[[], None],
        parent: Any | None = None,
        *,
        on_toggle_floating: Callable[[bool], None] | None = None,
        floating_visible: bool = True,
    ) -> None:
        if not _PYSIDE6_AVAILABLE:
            raise RuntimeError("未安装 PySide6，无法创建系统托盘。")
        self._on_toggle = on_toggle
        self._on_settings = on_settings
        self._on_quit = on_quit
        self._on_toggle_floating = on_toggle_floating
        self._active = False

        self._tray = QSystemTrayIcon(parent)
        self._menu = QMenu()
        self._ocr_dialog: QDialog | None = None

        self._toggle_action = QAction("开启翻译", self._menu)
        self._toggle_action.triggered.connect(self._on_toggle)
        self._menu.addAction(self._toggle_action)

        self._floating_action = QAction("显示悬浮窗", self._menu)
        self._floating_action.setCheckable(True)
        self._floating_action.setChecked(bool(floating_visible))
        self._floating_action.triggered.connect(self._handle_floating_triggered)
        self._menu.addAction(self._floating_action)

        self._settings_action = QAction("设置…", self._menu)
        self._settings_action.triggered.connect(self._on_settings)
        self._menu.addAction(self._settings_action)
        self._menu.addAction("使用说明", lambda: show_help(self._menu))

        self._menu.addSeparator()

        self._quit_action = QAction("退出", self._menu)
        self._quit_action.triggered.connect(self._on_quit)
        self._menu.addAction(self._quit_action)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        self.set_state("idle", active=False)

    def _handle_floating_triggered(self, checked: bool) -> None:
        if self._on_toggle_floating is not None:
            self._on_toggle_floating(bool(checked))

    def set_floating_checked(self, visible: bool) -> None:
        """同步托盘菜单中「显示悬浮窗」的勾选状态，不触发切换回调。"""
        self._floating_action.blockSignals(True)
        try:
            self._floating_action.setChecked(bool(visible))
        finally:
            self._floating_action.blockSignals(False)

    def _on_activated(self, reason: Any) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._on_toggle()

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def set_state(self, state: str, active: bool = False) -> None:
        self._active = active
        label = STATE_LABELS.get(state, state)
        if active and state == "idle":
            label = "译文显示中"
        self._toggle_action.setText("关闭翻译" if active else "开启翻译")
        self._tray.setToolTip(f"屏幕实时翻译（{label}）")
        self._tray.setIcon(create_tray_icon(active=active or state != "idle"))

    def show_message(
        self,
        title: str,
        message: str,
        *,
        is_error: bool = False,
        msecs: int = 3500,
    ) -> None:
        if is_error:
            self._tray.setIcon(create_tray_icon(active=self._active, is_error=True))
            icon = QSystemTrayIcon.MessageIcon.Critical
        else:
            icon = QSystemTrayIcon.MessageIcon.Information
        if is_error and title in {"翻译失败", "OCR 后端切换失败"}:
            # 通知接口传入的是脱敏后的文字，而不是底层异常对象。
            for backend in ("paddle", "tesseract"):
                if backend in message.lower():
                    self._show_ocr_error(backend, message)
                    break
        if QSystemTrayIcon.supportsMessages():
            self._tray.showMessage(title, message, icon, msecs)

    def _show_ocr_error(self, backend: str, message: str) -> None:
        if self._ocr_dialog is None:
            self._ocr_dialog = QDialog()
            self._ocr_dialog.setWindowTitle("OCR 识别失败 · 安装说明")
            self._ocr_dialog.resize(520, 400)
            layout = QVBoxLayout(self._ocr_dialog)
            self._ocr_error_panel = OcrInstallPanel(self._ocr_dialog)
            layout.addWidget(self._ocr_error_panel)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.button(QDialogButtonBox.StandardButton.Close).setText("关闭")
            buttons.rejected.connect(self._ocr_dialog.reject)
            layout.addWidget(buttons)
        self._ocr_error_panel.set_backend(backend, message)
        self._ocr_dialog.show()
        self._ocr_dialog.raise_()
        self._ocr_dialog.activateWindow()
