"""F1 后端测试：新增配置字段序列化/校验、设置热键注册重绑（ID=3）与热键冲突处理。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import pytest

from src.app_controller import AppController
from src.config.schema import AppConfig
from src.config.settings import JsonConfigStore
from src.models.types import CapturedImage, Hotkey, OcrBlock, OcrResult, Rect, TranslatedBlock


class RecordingHotkeyManager:
    """记录热键与 hotkey_id，并模拟 Win32 下重复按键或重复 ID 的冲突校验。"""

    def __init__(self) -> None:
        self.registered: dict[Hotkey, tuple[int, Callable[[], None]]] = {}
        self.unregistered: list[Hotkey] = []
        self.unregister_all_called = 0

    def register(self, hotkey: Hotkey, callback: Callable[[], None], *, hotkey_id: int = 1) -> None:
        if hotkey in self.registered:
            raise ValueError(f"duplicate key: {hotkey}")
        if any(existing_id == hotkey_id for existing_id, _ in self.registered.values()):
            raise RuntimeError(f"duplicate hotkey_id: {hotkey_id}")
        self.registered[hotkey] = (hotkey_id, callback)

    def unregister(self, hotkey: Hotkey) -> None:
        self.unregistered.append(hotkey)
        self.registered.pop(hotkey, None)

    def unregister_all(self) -> None:
        self.unregister_all_called += 1
        self.registered.clear()


class DummyCapture:
    def capture_active_window(self) -> CapturedImage:
        return CapturedImage(bitmap=b"\x89PNG\r\n", width=400, height=300, rect=Rect(0, 0, 400, 300))


class DummyOcr:
    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult:
        return OcrResult(blocks=[OcrBlock(text="Hello", rect=Rect(10, 10, 80, 24))], language="en", engine="dummy")


class DummyTranslator:
    def translate_batch(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        return ["你好" for _ in texts]


class DummyOverlay:
    def __init__(self) -> None:
        self.visible = False
        self.blocks: list[TranslatedBlock] = []

    def set_target_rect(self, rect: Rect) -> None:
        pass

    def render(self, blocks: list[TranslatedBlock]) -> None:
        self.blocks = list(blocks)

    def show(self) -> None:
        self.visible = True

    def hide(self) -> None:
        self.visible = False

    def clear(self) -> None:
        self.blocks = []


@dataclass
class DummyNotifier:
    messages: list[tuple[str, str, bool]] = field(default_factory=list)
    states: list[tuple[str, bool]] = field(default_factory=list)

    def show_message(self, title: str, message: str, *, is_error: bool = False) -> None:
        self.messages.append((title, message, is_error))

    def set_state(self, state: str, active: bool = False) -> None:
        self.states.append((state, active))


class MemorySecretStore:
    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, provider: str) -> str | None:
        return self._data.get(provider)

    def set(self, provider: str, secret: str) -> None:
        self._data[provider] = secret

    def delete(self, provider: str) -> None:
        self._data.pop(provider, None)


def test_schema_new_fields_defaults_and_store_roundtrip(tmp_path) -> None:
    default_cfg = AppConfig()
    assert default_cfg.settings_hotkey == "Ctrl+Alt+S"
    assert default_cfg.floating_button_enabled is True
    assert default_cfg.floating_button_pos == ""

    dumped = default_cfg.to_dict()
    assert "api_key" not in dumped
    assert dumped["settings_hotkey"] == "Ctrl+Alt+S"
    assert dumped["floating_button_enabled"] is True
    assert dumped["floating_button_pos"] == ""

    store = JsonConfigStore(tmp_path / "config.json", secret_store=MemorySecretStore())
    custom = AppConfig(
        api_key="sk-secret",
        settings_hotkey="Ctrl+Shift+S",
        floating_button_enabled=False,
        floating_button_pos="320,180",
    )
    store.save(custom)
    loaded = store.load()
    assert loaded == custom
    assert loaded.settings_hotkey == "Ctrl+Shift+S"
    assert loaded.floating_button_enabled is False
    assert loaded.floating_button_pos == "320,180"


def test_schema_from_dict_validates_field_types_and_legacy_defaults() -> None:
    legacy = AppConfig.from_dict({"hotkey": "F9"})
    assert legacy.hotkey == "F9"
    assert legacy.settings_hotkey == "Ctrl+Alt+S"
    assert legacy.floating_button_enabled is True
    assert legacy.floating_button_pos == ""

    for bad_bool in ("true", 1, None, []):
        with pytest.raises(ValueError, match="布尔值"):
            AppConfig.from_dict({"floating_button_enabled": bad_bool})

    for bad_str in (123, True, [10, 20]):
        with pytest.raises(ValueError, match="字符串"):
            AppConfig.from_dict({"settings_hotkey": bad_str})
        with pytest.raises(ValueError, match="字符串"):
            AppConfig.from_dict({"floating_button_pos": bad_str})


def test_settings_hotkey_uses_id_3_no_conflict_with_main_and_esc() -> None:
    keys = RecordingHotkeyManager()
    overlay = DummyOverlay()
    notifier = DummyNotifier()
    settings_opened: list[str] = []
    dispatched: list[Callable[[], None]] = []

    def run_on_ui(fn: Callable[[], None]) -> None:
        dispatched.append(fn)
        fn()

    ctl = AppController(
        cfg=AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Ctrl+Alt+S"),
        hotkey_manager=keys,
        capture=DummyCapture(),
        ocr=DummyOcr(),
        translator=DummyTranslator(),
        overlay=overlay,
        notifier=notifier,
        ui_dispatcher=run_on_ui,
        on_settings=lambda: settings_opened.append("opened"),
    )
    ctl.start()

    main_hk = Hotkey.parse("Ctrl+Alt+T")
    settings_hk = Hotkey.parse("Ctrl+Alt+S")
    esc_hk = Hotkey((), "esc")

    assert keys.registered[main_hk][0] == 1
    assert keys.registered[settings_hk][0] == 3

    # 触发设置热键，确认经 ui_dispatcher 回调 on_settings
    keys.registered[settings_hk][1]()
    assert settings_opened == ["opened"]
    assert len(dispatched) == 1

    # 触发主热键渲染覆盖层，确认 ID 1/2/3 同时存在且互不冲突
    ctl.toggle()
    assert ctl.wait_for_idle(timeout=3.0)
    assert overlay.visible is True
    assert keys.registered[main_hk][0] == 1
    assert keys.registered[esc_hk][0] == 2
    assert keys.registered[settings_hk][0] == 3
    assert {hid for hid, _ in keys.registered.values()} == {1, 2, 3}
    assert notifier.messages == []

    ctl.stop()
    assert keys.unregister_all_called == 1
    assert keys.registered == {}


def test_update_config_rebinds_swaps_and_clears_settings_hotkey() -> None:
    keys = RecordingHotkeyManager()
    notifier = DummyNotifier()
    ctl = AppController(
        cfg=AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Ctrl+Alt+S"),
        hotkey_manager=keys,
        capture=DummyCapture(),
        ocr=DummyOcr(),
        translator=DummyTranslator(),
        overlay=DummyOverlay(),
        notifier=notifier,
        on_settings=lambda: None,
    )
    ctl.start()

    # 修改 settings_hotkey 触发注销旧键并重绑新键（保持 hotkey_id=3）
    ctl.update_config(AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Ctrl+Shift+S"))
    assert Hotkey.parse("Ctrl+Alt+S") in keys.unregistered
    assert keys.registered[Hotkey.parse("Ctrl+Shift+S")][0] == 3
    assert keys.registered[Hotkey.parse("Ctrl+Alt+T")][0] == 1

    # 互换主热键与设置热键不应误报冲突
    ctl.update_config(AppConfig(hotkey="Ctrl+Shift+S", settings_hotkey="Ctrl+Alt+T"))
    assert keys.registered[Hotkey.parse("Ctrl+Shift+S")][0] == 1
    assert keys.registered[Hotkey.parse("Ctrl+Alt+T")][0] == 3
    assert notifier.messages == []

    # 清空 settings_hotkey 应注销并不报错
    ctl.update_config(AppConfig(hotkey="Ctrl+Shift+S", settings_hotkey=""))
    assert set(keys.registered) == {Hotkey.parse("Ctrl+Shift+S")}
    assert notifier.messages == []

    # 重新设置 settings_hotkey 应重新注册
    ctl.update_config(AppConfig(hotkey="Ctrl+Shift+S", settings_hotkey="F10"))
    assert keys.registered[Hotkey.parse("F10")][0] == 3
    assert notifier.messages == []


def test_hotkey_conflict_and_invalid_settings_hotkey_notify_without_crash() -> None:
    keys = RecordingHotkeyManager()
    notifier = DummyNotifier()
    ctl = AppController(
        cfg=AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Ctrl+Alt+T"),
        hotkey_manager=keys,
        capture=DummyCapture(),
        ocr=DummyOcr(),
        translator=DummyTranslator(),
        overlay=DummyOverlay(),
        notifier=notifier,
        on_settings=lambda: None,
    )
    ctl.start()

    # 主热键注册成功，冲突的设置热键跳过并给出中文错误提示
    assert set(keys.registered) == {Hotkey.parse("Ctrl+Alt+T")}
    assert keys.registered[Hotkey.parse("Ctrl+Alt+T")][0] == 1
    assert len(notifier.messages) == 1
    title, msg, is_err = notifier.messages[-1]
    assert is_err is True
    assert "冲突" in title and "相同" in msg

    # 改为不冲突热键后应恢复注册
    ctl.update_config(AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Ctrl+Alt+S"))
    assert keys.registered[Hotkey.parse("Ctrl+Alt+S")][0] == 3

    # 将主热键改成与当前设置热键相同也应给出可读中文提示而不崩溃
    ctl.update_config(AppConfig(hotkey="Ctrl+Alt+S", settings_hotkey="Ctrl+Alt+S"))
    title, msg, is_err = notifier.messages[-1]
    assert is_err is True
    assert "冲突" in title and "相同" in msg
    assert keys.registered[Hotkey.parse("Ctrl+Alt+S")][0] == 3

    # 非法热键字符串给出中文错误提示而不崩溃
    ctl.update_config(AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Invalid++"))
    title, msg, is_err = notifier.messages[-1]
    assert is_err is True
    assert "设置热键注册失败" in title


def test_settings_hotkey_esc_skips_overlay_escape_without_conflict() -> None:
    keys = RecordingHotkeyManager()
    overlay = DummyOverlay()
    ctl = AppController(
        cfg=AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Esc"),
        hotkey_manager=keys,
        capture=DummyCapture(),
        ocr=DummyOcr(),
        translator=DummyTranslator(),
        overlay=overlay,
        on_settings=lambda: None,
    )
    ctl.start()
    esc_hk = Hotkey((), "esc")
    assert keys.registered[esc_hk][0] == 3

    ctl.toggle()
    assert ctl.wait_for_idle(timeout=3.0)
    assert overlay.visible is True
    # 覆盖层 Esc 应跳过注册，保留设置热键 ID 3
    assert keys.registered[esc_hk][0] == 3
    ctl.stop()


def test_main_registers_hotkey_that_opens_settings(monkeypatch, tmp_path) -> None:
    from unittest.mock import Mock

    import main

    keys = RecordingHotkeyManager()
    store = JsonConfigStore(tmp_path / "config.json", secret_store=MemorySecretStore())
    monkeypatch.setattr(main, "create_hotkey_manager", lambda: keys)
    monkeypatch.setattr(main, "JsonConfigStore", lambda: store)

    # Keep the startup wiring and controller real, without touching the desktop.
    app = Mock()
    app.instance.return_value.exec.return_value = 0
    monkeypatch.setattr("PySide6.QtWidgets.QApplication", app)
    for widget in ("FloatingButton", "TrayController", "QtOverlayWindow", "QtRegionSelector"):
        monkeypatch.setattr(main, widget, Mock())
    dialog = Mock()
    monkeypatch.setattr(main, "SettingsDialog", dialog)

    assert main.main([]) == 0
    shortcut = Hotkey.parse("Ctrl+Alt+S")
    assert shortcut in keys.registered
    keys.registered[shortcut][1]()
    dialog.return_value.exec.assert_called_once_with()


def test_without_on_settings_skips_settings_hotkey_registration() -> None:
    keys = RecordingHotkeyManager()
    ctl = AppController(
        cfg=AppConfig(hotkey="Ctrl+Alt+T", settings_hotkey="Ctrl+Alt+S"),
        hotkey_manager=keys,
        capture=DummyCapture(),
        ocr=DummyOcr(),
        translator=DummyTranslator(),
        overlay=DummyOverlay(),
    )
    ctl.start()
    assert set(keys.registered) == {Hotkey.parse("Ctrl+Alt+T")}
