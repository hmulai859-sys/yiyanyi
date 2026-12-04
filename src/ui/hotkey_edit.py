"""单个全局热键的录制框；只有完整的组合才能替换原值。"""
from __future__ import annotations

import sys

from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtGui import QContextMenuEvent, QFocusEvent, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu, QToolTip

from src.models.types import Hotkey

Key = Qt.Key
Mod = Qt.KeyboardModifier
# Qt on macOS normally reports Command as Control and physical Control as Meta.
_MAC_SWAP = sys.platform == "darwin" and not QCoreApplication.testAttribute(Qt.ApplicationAttribute.AA_MacDontSwapCtrlAndMeta)
_MODS = {
    Key.Key_Control: (Mod.ControlModifier, "Win" if _MAC_SWAP else "Ctrl"),
    Key.Key_Alt: (Mod.AltModifier, "Alt"),
    Key.Key_Shift: (Mod.ShiftModifier, "Shift"),
    Key.Key_Meta: (Mod.MetaModifier, "Ctrl" if _MAC_SWAP else "Win"),
}
_KEY_NAMES = {
    Key.Key_Space: "Space", Key.Key_Return: "Enter", Key.Key_Enter: "Enter",
    Key.Key_Home: "Home", Key.Key_End: "End", Key.Key_Insert: "Insert",
    Key.Key_Left: "Left", Key.Key_Right: "Right", Key.Key_Up: "Up", Key.Key_Down: "Down",
    Key.Key_PageUp: "PageUp", Key.Key_PageDown: "PageDown", Key.Key_Tab: "Tab",
}
_HINT = "按下组合键，或右键手动输入"


class HotkeyEdit(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setPlaceholderText(_HINT)
        self.setToolTip("点此按下组合键；Esc 取消，退格或 Delete 清空。也可粘贴或右键手动输入。")
        self._before: str | None = None
        self._main_key: int | None = None

    def _finish(self, *, cancel=False):
        if cancel and self._before is not None:
            self.setText(self._before)
        self._before = self._main_key = None
        self.setPlaceholderText(_HINT)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()  # Ctrl+A 等组合在录制时不再触发表单快捷操作。
            return True
        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if event.isAutoRepeat():
            return
        if key == Key.Key_Escape:
            self._finish(cancel=True)
            return
        if key in (Key.Key_Delete, Key.Key_Backspace):
            self._finish()
            self.clear()
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            self._apply_text(QApplication.clipboard().text())
            return
        if self._before is None:
            self._before = self.text()
        flags = event.modifiers()
        if key in _MODS:
            if self._main_key is None:
                flags |= _MODS[key][0]
                mods = [name for flag, name in _MODS.values() if flags & flag]
                self.clear()
                self.setPlaceholderText("+".join([*mods, "…"]))
            return
        if Key.Key_A <= key <= Key.Key_Z or Key.Key_0 <= key <= Key.Key_9:
            name = chr(key)
        elif Key.Key_F1 <= key <= Key.Key_F24:
            name = f"F{key - Key.Key_F1 + 1}"
        else:
            name = _KEY_NAMES.get(key)
        if name is None:
            self._finish(cancel=True)
            self._hint("不支持此键。请用字母、数字、F1～F24 或导航键。")
            return
        mods = [name for flag, name in _MODS.values() if flags & flag]
        self.setText("+".join([*mods, name]))
        self._main_key = key

    def keyReleaseEvent(self, event: QKeyEvent):
        if event.isAutoRepeat():
            return
        if event.key() == self._main_key:
            self._finish()
        elif self._main_key is None and event.key() in _MODS and self._before is not None:
            remaining = event.modifiers() & ~_MODS[event.key()][0]
            mods = [name for flag, name in _MODS.values() if remaining & flag]
            if mods:
                self.setPlaceholderText("+".join([*mods, "…"]))
            else:
                self._finish(cancel=True)

    def focusOutEvent(self, event: QFocusEvent):
        self._finish(cancel=True)
        super().focusOutEvent(event)

    def _hint(self, message: str):
        QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()), message, self)

    def _apply_text(self, text: str):
        self._finish(cancel=True)
        try:
            Hotkey.parse(text.strip())
        except ValueError:
            self._hint("请输入完整热键，例如 Ctrl+Alt+T 或 F9。")
        else:
            self.setText(text.strip())

    def contextMenuEvent(self, event: QContextMenuEvent):
        menu = QMenu(self)
        paste = menu.addAction("粘贴热键")
        edit = menu.addAction("手动输入…")
        choice = menu.exec(event.globalPos())
        if choice is paste:
            self._apply_text(QApplication.clipboard().text())
        elif choice is edit:
            text, ok = QInputDialog.getText(self, "手动输入热键", "热键（例如 Ctrl+Alt+T）：", text=self.text())
            if ok:
                self._apply_text(text)
