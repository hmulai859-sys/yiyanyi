"""悬浮窗按钮、托盘悬浮窗开关与设置面板新热键校验的单元测试。"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from src.config.schema import AppConfig
from src.ui.floating_button import BUTTON_SIZE, FloatingButton
from src.ui.settings_dialog import SettingsDialog
from src.ui.tray import TrayController


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["test-floating", "-platform", "offscreen"])


def _send_mouse(
    app: QApplication,
    widget: FloatingButton,
    event_type: QEvent.Type,
    local_pos: tuple[float, float],
    global_pos: tuple[float, float],
    button: Qt.MouseButton,
    buttons: Qt.MouseButton,
) -> None:
    event = QMouseEvent(
        event_type,
        QPointF(*local_pos),
        QPointF(*global_pos),
        button,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )
    app.sendEvent(widget, event)


def test_single_click_triggers_on_click_once(app):
    clicks: list[int] = []
    btn = FloatingButton(on_click=lambda: clicks.append(1), initial_position=(100, 120))
    try:
        assert btn.width() == BUTTON_SIZE and btn.height() == BUTTON_SIZE
        assert not btn.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        _send_mouse(app, btn, QEvent.Type.MouseButtonPress, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        _send_mouse(app, btn, QEvent.Type.MouseButtonRelease, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        assert len(clicks) == 1
    finally:
        btn.close()


def test_drag_moves_window_without_triggering_click(app):
    clicks: list[int] = []
    positions: list[tuple[int, int]] = []
    btn = FloatingButton(
        on_click=lambda: clicks.append(1),
        on_position_changed=lambda x, y: positions.append((x, y)),
        initial_position=(100, 120),
    )
    try:
        _send_mouse(app, btn, QEvent.Type.MouseButtonPress, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        _send_mouse(app, btn, QEvent.Type.MouseMove, (58, 68), (158, 188),
                    Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
        _send_mouse(app, btn, QEvent.Type.MouseButtonRelease, (58, 68), (158, 188),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        assert clicks == []
        assert btn.current_position() == (130, 160)
        assert positions == [(130, 160)]
    finally:
        btn.close()


def test_set_busy_disables_click_until_restored(app):
    clicks: list[int] = []
    btn = FloatingButton(on_click=lambda: clicks.append(1), initial_position=(100, 120))
    try:
        btn.set_busy(True)
        assert btn.is_busy is True
        _send_mouse(app, btn, QEvent.Type.MouseButtonPress, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        _send_mouse(app, btn, QEvent.Type.MouseButtonRelease, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        assert clicks == []

        btn.set_busy(False)
        assert btn.is_busy is False
        _send_mouse(app, btn, QEvent.Type.MouseButtonPress, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        _send_mouse(app, btn, QEvent.Type.MouseButtonRelease, (28, 28), (128, 148),
                    Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
        assert len(clicks) == 1
    finally:
        btn.close()


def test_current_position_and_move_to(app):
    btn = FloatingButton(initial_position=(210, 260))
    try:
        assert btn.current_position() == (210, 260)
        btn.move_to(340, 420)
        assert btn.current_position() == (340, 420)
    finally:
        btn.close()


def test_context_menu_triggers_hide_and_settings(app):
    hidden: list[bool] = []
    opened: list[bool] = []
    btn = FloatingButton(
        on_hide=lambda: hidden.append(True),
        on_open_settings=lambda: opened.append(True),
        initial_position=(100, 100),
    )
    try:
        menu = btn._build_context_menu()
        actions = {a.text(): a for a in menu.actions()}
        assert "隐藏悬浮窗" in actions
        assert "打开设置" in actions
        actions["隐藏悬浮窗"].trigger()
        actions["打开设置"].trigger()
        assert hidden == [True]
        assert opened == [True]
    finally:
        btn.close()


def test_settings_dialog_blocks_conflicting_settings_hotkey(app, monkeypatch):
    warnings: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, text: warnings.append((title, text)) or QMessageBox.StandardButton.Ok,
    )
    saved: list[AppConfig] = []
    dialog = SettingsDialog(AppConfig(hotkey="Ctrl+Alt+T"), on_saved=saved.append)
    try:
        dialog._settings_hotkey_edit.setText("Ctrl+Alt+T")
        with pytest.raises(ValueError, match="主热键"):
            dialog.build_config()

        dialog._on_save_clicked()
        assert saved == []
        assert dialog.result_config is None
        assert len(warnings) == 1
        assert "主热键" in warnings[0][1]
    finally:
        dialog.close()


def test_settings_dialog_floating_button_checkbox_and_settings_hotkey(app):
    dialog = SettingsDialog(AppConfig(hotkey="Ctrl+Alt+T"))
    try:
        assert dialog._floating_button_checkbox.isChecked() is True
        dialog._floating_button_checkbox.setChecked(False)
        dialog._settings_hotkey_edit.setText("Ctrl+Alt+P")
        cfg = dialog.build_config()
        assert getattr(cfg, "floating_button_enabled") is False
        assert getattr(cfg, "settings_hotkey") == "Ctrl+Alt+P"
        # 保存路径必须能真正落盘，否则设置一存就抛 ValueError。
        roundtrip = AppConfig.from_dict(cfg.to_dict())
        assert roundtrip.floating_button_enabled is False
    finally:
        dialog.close()


def test_tray_floating_toggle_action(app):
    toggled: list[bool] = []
    tray = TrayController(
        lambda: None,
        lambda: None,
        lambda: None,
        on_toggle_floating=toggled.append,
        floating_visible=True,
    )
    action = next((a for a in tray._tray.contextMenu().actions() if a.text() == "显示悬浮窗"), None)
    assert action is not None
    assert action.isCheckable()
    assert action.isChecked() is True
    action.trigger()
    assert toggled == [False]
    tray.set_floating_checked(True)
    assert action.isChecked() is True
    assert toggled == [False]
