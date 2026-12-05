"""User-visible keyboard recording and in-app guidance."""
import sys

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QTextBrowser

from src.config.schema import AppConfig
from src.ui.settings_dialog import SettingsDialog


# QTest takes Qt modifier codes. On macOS, physical Control normally sends Meta.
if sys.platform == "darwin" and not QCoreApplication.testAttribute(Qt.ApplicationAttribute.AA_MacDontSwapCtrlAndMeta):
    CTRL_KEY, CTRL_MOD, SYSTEM_MOD = Qt.Key.Key_Meta, Qt.KeyboardModifier.MetaModifier, Qt.KeyboardModifier.ControlModifier
else:
    CTRL_KEY, CTRL_MOD, SYSTEM_MOD = Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.MetaModifier


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["test-guidance", "-platform", "offscreen"])


@pytest.mark.parametrize(("key", "modifier", "expected"), [
    (Qt.Key.Key_A, CTRL_MOD, "Ctrl+A"),
    (Qt.Key.Key_F9, SYSTEM_MOD, "Win+F9"),
    (Qt.Key.Key_3, Qt.KeyboardModifier.AltModifier, "Alt+3"),
    (Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier, "Shift+Left"),
    (Qt.Key.Key_F1, Qt.KeyboardModifier.NoModifier, "F1"),
    (Qt.Key.Key_F24, Qt.KeyboardModifier.NoModifier, "F24"),
])
def test_key_chord_replaces_previous_hotkey(app, key, modifier, expected):
    dialog = SettingsDialog(AppConfig())
    QTest.keyClick(dialog._hotkey_edit, key, modifier)
    assert dialog._hotkey_edit.text() == expected
    assert dialog.build_config().hotkey == expected


def test_modifier_only_previews_but_never_changes_hotkey(app):
    dialog = SettingsDialog(AppConfig(hotkey=""))
    edit = dialog._hotkey_edit
    QTest.keyPress(edit, CTRL_KEY)
    assert "Ctrl+" in (edit.placeholderText() + edit.text())
    QTest.keyRelease(edit, CTRL_KEY)
    assert edit.text() == ""
    with pytest.raises(ValueError):
        dialog.build_config()


def test_escape_cancels_chord_and_delete_clears(app):
    dialog = SettingsDialog(AppConfig(hotkey="F9"))
    edit = dialog._hotkey_edit
    app.sendEvent(edit, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_A, CTRL_MOD))
    assert edit.text() == "Ctrl+A"
    QTest.keyClick(edit, Qt.Key.Key_Escape)
    assert edit.text() == "F9"
    QTest.keyClick(edit, Qt.Key.Key_Delete)
    assert edit.text() == ""


@pytest.mark.parametrize(("backend", "command"), [
    ("paddle", "pip install paddlepaddle paddleocr Pillow"),
    ("tesseract", "pip install pytesseract Pillow"),
])
def test_backend_switch_shows_copyable_install_steps(app, backend, command):
    dialog = SettingsDialog(AppConfig())
    dialog.show()
    try:
        combo = dialog._ocr_backend_combo
        combo.setCurrentIndex(combo.findData(backend))
        browser = next((b for b in dialog.findChildren(QTextBrowser) if b.isVisible()), None)
        assert browser is not None and command in browser.toPlainText()
        if backend == "tesseract":
            for phrase in ("UB-Mannheim", "brew install tesseract", "sudo apt install tesseract-ocr",
                           "tesseract-ocr-chi-sim", "chi_sim.traineddata"):
                assert phrase in browser.toPlainText()
        copy_button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "复制命令")
        copy_button.click()
        assert command in app.clipboard().text()
    finally:
        dialog.close()


def test_recognition_dependency_error_opens_actionable_guide(app, monkeypatch):
    from src.ui.tray import TrayController
    monkeypatch.setattr("PySide6.QtWidgets.QSystemTrayIcon.supportsMessages", lambda: False)
    tray = TrayController(lambda: None, lambda: None, lambda: None)
    message = "Tesseract 识别失败，请检查可执行文件及所选语言数据包。"
    tray.show_message("翻译失败", message, is_error=True)
    windows = [w for w in app.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()]
    try:
        assert any(message in b.toPlainText() and "pip install pytesseract Pillow" in b.toPlainText()
                   for w in windows for b in w.findChildren(QTextBrowser))
    finally:
        for w in windows:
            w.close()


@pytest.mark.parametrize("entry", ["tray", "settings"])
def test_help_opens_with_seven_sections_from_both_entries(app, entry):
    from src.ui.tray import TrayController
    if entry == "tray":
        tray = TrayController(lambda: None, lambda: None, lambda: None)
        action = next((a for a in tray._tray.contextMenu().actions() if a.text() == "使用说明"), None)
        assert action is not None
        action.trigger()
    else:
        dialog = SettingsDialog(AppConfig())
        button = next((b for b in dialog.findChildren(QPushButton) if b.text() == "查看使用说明"), None)
        assert button is not None
        button.click()
    help_window = next(w for w in app.topLevelWidgets() if w.isVisible() and "使用说明" in w.windowTitle())
    try:
        text = help_window.findChild(QTextBrowser).toPlainText()
        for topic in ("快速开始", "热键设置", "捕获模式", "OCR 后端", "翻译配置", "常见问题", "API Key 安全"):
            assert topic in text.splitlines()
    finally:
        help_window.close()
