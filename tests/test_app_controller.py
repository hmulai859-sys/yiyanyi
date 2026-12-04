"""AppController 状态机、覆盖层辅助逻辑、设置校验与主入口集成测试（无 GUI 依赖）。"""
from __future__ import annotations

import importlib
import threading
from dataclasses import dataclass, field
from typing import Callable

import pytest

import main as app_main
from src.app_controller import (
    STATE_CAPTURING,
    STATE_IDLE,
    STATE_OCR,
    STATE_RENDERING,
    STATE_TRANSLATING,
    AppController,
)
from src.config.schema import AppConfig
from src.models.types import CapturedImage, Hotkey, OcrBlock, OcrResult, Rect, TranslatedBlock
from src.overlay.overlay_window import (
    GWL_EXSTYLE,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TRANSPARENT,
    apply_win32_click_through,
    compute_local_rect,
    coordinate_scale_for_platform,
    physical_to_logical_rect,
)
from src.overlay.region_selector import normalize_selection_rect
from src.ui.settings_dialog import validate_and_build_config


class StubHotkeyManager:
    def __init__(self) -> None:
        self.registered: dict[Hotkey, Callable[[], None]] = {}
        self.unregistered: list[Hotkey] = []
        self.unregister_all_called = 0

    def register(self, hotkey: Hotkey, callback: Callable[[], None], *, hotkey_id: int = 1) -> None:
        if hotkey in self.registered:
            raise ValueError('duplicate key')
        self.registered[hotkey] = callback

    def unregister(self, hotkey: Hotkey) -> None:
        self.unregistered.append(hotkey)
        self.registered.pop(hotkey, None)

    def unregister_all(self) -> None:
        self.unregister_all_called += 1
        self.registered.clear()


class StubCaptureBackend:
    name = "stub-capture"

    def __init__(self, image: CapturedImage | None = None, error: Exception | None = None) -> None:
        self.image = image or CapturedImage(
            bitmap=b"\x89PNG\r\n",
            width=800,
            height=600,
            rect=Rect(100, 50, 800, 600),
        )
        self.error = error
        self.calls: list[tuple[str, Rect | None]] = []
        self.thread_ids: list[int] = []

    def _capture(self, mode: str, rect: Rect | None = None) -> CapturedImage:
        self.calls.append((mode, rect))
        self.thread_ids.append(threading.get_ident())
        if self.error is not None:
            raise self.error
        if rect is not None:
            return CapturedImage(bitmap=self.image.bitmap, width=rect.width, height=rect.height, rect=rect)
        return self.image

    def capture_active_window(self) -> CapturedImage:
        return self._capture("active_window")

    def capture_fullscreen(self) -> CapturedImage:
        return self._capture("fullscreen")

    def capture_rect(self, rect: Rect) -> CapturedImage:
        return self._capture("region", rect)

    def capture_window(self, hwnd: int) -> CapturedImage:
        return self._capture("window")


class StubOcrEngine:
    name = "stub-ocr"

    def __init__(self, blocks: list[OcrBlock] | None = None, error: Exception | None = None) -> None:
        self.blocks = (
            blocks
            if blocks is not None
            else [
                OcrBlock(text="Hello", rect=Rect(120, 80, 100, 30)),
                OcrBlock(text="World", rect=Rect(120, 120, 100, 30)),
            ]
        )
        self.error = error
        self.calls: list[list[str]] = []
        self.started_event: threading.Event | None = None
        self.release_event: threading.Event | None = None

    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult:
        self.calls.append(list(languages))
        if self.started_event is not None:
            self.started_event.set()
        if self.release_event is not None:
            self.release_event.wait(timeout=3.0)
        if self.error is not None:
            raise self.error
        return OcrResult(blocks=list(self.blocks), language="en", engine=self.name)


class StubTranslator:
    name = "stub-translator"

    def __init__(self, mapping: dict[str, str] | None = None, error: Exception | None = None) -> None:
        self.mapping = mapping or {"Hello": "你好", "World": "世界"}
        self.error = error
        self.calls: list[tuple[list[str], str, str]] = []

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        return self.translate_batch([text], source_lang, target_lang)[0]

    def translate_batch(self, texts: list[str], source_lang: str, target_lang: str) -> list[str]:
        self.calls.append((list(texts), source_lang, target_lang))
        if self.error is not None:
            raise self.error
        return [self.mapping.get(t, f"译:{t}") for t in texts]


class StubOverlay:
    def __init__(self) -> None:
        self.visible = False
        self.target_rect: Rect | None = None
        self.blocks: list[TranslatedBlock] = []
        self.show_count = 0
        self.hide_count = 0
        self.clear_count = 0

    def show(self) -> None:
        self.visible = True
        self.show_count += 1

    def hide(self) -> None:
        self.visible = False
        self.hide_count += 1

    def clear(self) -> None:
        self.blocks = []
        self.clear_count += 1

    def set_target_rect(self, rect: Rect) -> None:
        self.target_rect = rect

    def render(self, blocks: list[TranslatedBlock]) -> None:
        self.blocks = list(blocks)


@dataclass
class StubNotifier:
    messages: list[tuple[str, str, bool]] = field(default_factory=list)
    states: list[tuple[str, bool]] = field(default_factory=list)

    def show_message(self, title: str, message: str, *, is_error: bool = False) -> None:
        self.messages.append((title, message, is_error))

    def set_state(self, state: str, active: bool = False) -> None:
        self.states.append((state, active))


class StubRegionSelector:
    def __init__(self, rect: Rect | None) -> None:
        self.rect = rect
        self.called = 0

    def select_region(self) -> Rect | None:
        self.called += 1
        return self.rect


def test_state_machine_full_cycle_and_toggle_off() -> None:
    cfg = AppConfig(api_key="sk-test-secret")
    hotkeys = StubHotkeyManager()
    capture = StubCaptureBackend()
    ocr = StubOcrEngine()
    translator = StubTranslator()
    overlay = StubOverlay()
    notifier = StubNotifier()
    states: list[str] = []

    controller = AppController(
        cfg=cfg,
        hotkey_manager=hotkeys,
        capture=capture,
        ocr=ocr,
        translator=translator,
        overlay=overlay,
        notifier=notifier,
        on_state_change=states.append,
    )
    controller.start()
    assert Hotkey.parse(cfg.hotkey) in hotkeys.registered

    main_tid = threading.get_ident()
    controller.toggle()
    assert controller.wait_for_idle(timeout=3.0)

    assert states == [
        STATE_IDLE,
        STATE_CAPTURING,
        STATE_OCR,
        STATE_TRANSLATING,
        STATE_RENDERING,
        STATE_IDLE,
    ]
    assert capture.thread_ids and capture.thread_ids[0] != main_tid
    assert controller.state == STATE_IDLE
    assert controller.is_overlay_visible is True
    assert overlay.visible is True
    assert overlay.target_rect == Rect(100, 50, 800, 600)
    assert [b.translated_text for b in overlay.blocks] == ["你好", "世界"]
    assert overlay.blocks[0].rect == Rect(120, 80, 100, 30)

    # 再次按热键关闭覆盖层
    controller.toggle()
    assert controller.is_overlay_visible is False
    assert overlay.visible is False
    assert overlay.blocks == []

    controller.stop()
    assert hotkeys.unregister_all_called == 1


@pytest.mark.parametrize('close_via', ['esc', 'main', 'stop'])
def test_esc_scoped_to_visible_overlay(close_via) -> None:
    esc = Hotkey((), 'esc')
    keys, overlay = StubHotkeyManager(), StubOverlay()
    ctl = AppController(AppConfig(), keys, StubCaptureBackend(), StubOcrEngine(), StubTranslator(), overlay)
    ctl.start()
    main_key = Hotkey.parse(ctl.config.hotkey)
    assert set(keys.registered) == {main_key}
    keys.registered[main_key]()
    assert ctl.wait_for_idle() and overlay.visible
    close = keys.registered[esc]
    ctl.update_config(AppConfig(hotkey='F9'))
    assert set(keys.registered) == {Hotkey.parse('F9'), esc}
    {'esc': close, 'main': keys.registered[Hotkey.parse('F9')], 'stop': ctl.stop}[close_via]()
    assert not overlay.visible and esc not in keys.registered and esc in keys.unregistered
    assert (Hotkey.parse('F9') in keys.registered) == (close_via != 'stop')
    close()  # WM_HOTKEY already queued before unregister must not restart translation.
    assert not overlay.visible and overlay.show_count == 1
    if close_via != 'stop':
        ctl.toggle()
        assert ctl.wait_for_idle() and overlay.visible
        close()  # Nor may an old callback dismiss a newer overlay.
        assert overlay.visible
    ctl.stop()


def test_esc_registration_failure_keeps_translation_and_main_hotkey(monkeypatch, caplog) -> None:
    keys, overlay = StubHotkeyManager(), StubOverlay()
    original = keys.register

    def refuse_esc(hotkey, callback, **kwargs):
        if hotkey == Hotkey((), 'esc'):
            assert overlay.visible
            raise RuntimeError('busy')
        original(hotkey, callback, **kwargs)

    monkeypatch.setattr(keys, 'register', refuse_esc)
    ctl = AppController(AppConfig(), keys, StubCaptureBackend(), StubOcrEngine(), StubTranslator(), overlay)
    ctl.start()
    ctl.toggle()
    assert ctl.wait_for_idle() and ctl.state == STATE_IDLE and overlay.visible
    assert 'Esc' in caplog.text
    keys.registered[Hotkey.parse(ctl.config.hotkey)]()
    assert not overlay.visible


def test_esc_released_after_post_show_error() -> None:
    keys, overlay = StubHotkeyManager(), StubOverlay()
    esc = Hotkey((), 'esc')

    def fail_after_show(state):
        if state == STATE_IDLE and overlay.visible:
            raise RuntimeError('post-show error')

    ctl = AppController(AppConfig(), keys, StubCaptureBackend(), StubOcrEngine(), StubTranslator(),
                        overlay, on_state_change=fail_after_show)
    ctl.start()
    ctl.toggle()
    assert ctl.wait_for_idle() and ctl.state == STATE_IDLE and not overlay.visible
    assert esc not in keys.registered and esc in keys.unregistered


def test_region_mode_capture_and_cancel() -> None:
    selected = Rect(200, 150, 300, 120)
    cfg = AppConfig(capture_mode="region")
    capture = StubCaptureBackend()
    overlay = StubOverlay()
    selector = StubRegionSelector(selected)

    controller = AppController(
        cfg=cfg,
        hotkey_manager=StubHotkeyManager(),
        capture=capture,
        ocr=StubOcrEngine(),
        translator=StubTranslator(),
        overlay=overlay,
        region_selector=selector,
    )
    controller.toggle()
    assert controller.wait_for_idle(timeout=3.0)
    assert selector.called == 1
    assert capture.calls == [("region", selected)]
    assert overlay.target_rect == selected
    assert overlay.visible is True

    # 关闭后再取消框选（返回 None）
    controller.toggle()
    selector.rect = None
    controller.toggle()
    assert controller.state == STATE_IDLE
    assert controller.is_overlay_visible is False
    assert len(capture.calls) == 1


def test_fullscreen_mode_and_empty_ocr() -> None:
    cfg = AppConfig(capture_mode="fullscreen")
    capture = StubCaptureBackend()
    ocr = StubOcrEngine(blocks=[])
    translator = StubTranslator()
    overlay = StubOverlay()
    notifier = StubNotifier()

    controller = AppController(
        cfg=cfg,
        hotkey_manager=StubHotkeyManager(),
        capture=capture,
        ocr=ocr,
        translator=translator,
        overlay=overlay,
        notifier=notifier,
    )
    controller.toggle()
    assert controller.wait_for_idle(timeout=3.0)

    assert capture.calls == [("fullscreen", None)]
    assert translator.calls == []
    assert overlay.visible is False
    assert controller.state == STATE_IDLE
    assert any("未识别到" in msg for _, msg, is_err in notifier.messages if not is_err)


def test_error_returns_idle_and_redacts_api_key() -> None:
    secret = "sk-super-secret-123456"
    cfg = AppConfig(api_key=secret)
    overlay = StubOverlay()
    notifier = StubNotifier()
    translator = StubTranslator(error=RuntimeError(f"401 Unauthorized for key {secret}"))

    controller = AppController(
        cfg=cfg,
        hotkey_manager=StubHotkeyManager(),
        capture=StubCaptureBackend(),
        ocr=StubOcrEngine(),
        translator=translator,
        overlay=overlay,
        notifier=notifier,
    )
    controller.toggle()
    assert controller.wait_for_idle(timeout=3.0)

    assert controller.state == STATE_IDLE
    assert controller.is_overlay_visible is False
    assert overlay.visible is False
    assert notifier.messages
    title, message, is_error = notifier.messages[-1]
    assert title == "翻译失败"
    assert is_error is True
    assert secret not in message
    assert "***" in message


def test_toggle_while_busy_cancels_in_flight_job() -> None:
    started = threading.Event()
    release = threading.Event()
    ocr = StubOcrEngine()
    ocr.started_event = started
    ocr.release_event = release
    overlay = StubOverlay()

    controller = AppController(
        cfg=AppConfig(),
        hotkey_manager=StubHotkeyManager(),
        capture=StubCaptureBackend(),
        ocr=ocr,
        translator=StubTranslator(),
        overlay=overlay,
    )
    controller.toggle()
    assert started.wait(timeout=2.0)

    # 任务进行中再次 toggle 应立即取消并回到 idle
    controller.toggle()
    assert controller.state == STATE_IDLE
    assert controller.is_overlay_visible is False

    release.set()
    assert controller.wait_for_idle(timeout=3.0)
    assert overlay.visible is False
    assert overlay.blocks == []


def test_update_config_rebinds_hotkey_ocr_and_translator() -> None:
    hotkeys = StubHotkeyManager()
    created_ocr: list[str] = []
    created_translators: list[str] = []

    def make_ocr(backend: str) -> StubOcrEngine:
        created_ocr.append(backend)
        return StubOcrEngine()

    def make_translator(cfg: AppConfig) -> StubTranslator:
        created_translators.append(f"{cfg.translator_provider}:{cfg.model}")
        return StubTranslator()

    controller = AppController(
        cfg=AppConfig(hotkey="Ctrl+Alt+T", ocr_backend="windows", model="deepseek-chat"),
        hotkey_manager=hotkeys,
        capture=StubCaptureBackend(),
        ocr=StubOcrEngine(),
        translator=StubTranslator(),
        overlay=StubOverlay(),
        ocr_factory=make_ocr,
        translator_factory=make_translator,
    )
    controller.start()
    assert Hotkey.parse("Ctrl+Alt+T") in hotkeys.registered

    new_cfg = AppConfig(
        hotkey="Ctrl+Shift+F9",
        ocr_backend="paddle",
        translator_provider="openai_compat",
        api_base="https://example.com/v1",
        model="custom-model",
    )
    controller.update_config(new_cfg)

    assert Hotkey.parse("Ctrl+Alt+T") in hotkeys.unregistered
    assert Hotkey.parse("Ctrl+Shift+F9") in hotkeys.registered
    assert created_ocr == ["paddle"]
    assert created_translators == ["openai_compat:custom-model"]


def test_overlay_and_region_helpers() -> None:
    class FakeUser32:
        def __init__(self) -> None:
            self.value = 0x100
            self.set_calls: list[tuple[int, int, int]] = []

        def GetWindowLongPtrW(self, hwnd: int, idx: int) -> int:  # noqa: N802
            assert idx == GWL_EXSTYLE
            return self.value

        def SetWindowLongPtrW(self, hwnd: int, idx: int, style: int) -> int:  # noqa: N802
            self.set_calls.append((hwnd, idx, style))
            self.value = style
            return style

    fake_user32 = FakeUser32()
    assert apply_win32_click_through(12345, user32=fake_user32) is True
    assert fake_user32.set_calls
    applied = fake_user32.set_calls[0][2]
    assert applied & WS_EX_LAYERED
    assert applied & WS_EX_TRANSPARENT
    assert applied & WS_EX_NOACTIVATE

    assert coordinate_scale_for_platform(2.0, platform="darwin") == 1.0
    assert coordinate_scale_for_platform(1.5, platform="win32") == 1.5
    assert physical_to_logical_rect(Rect(150, 300, 600, 450), dpr=1.5) == (100, 200, 400, 300)
    assert compute_local_rect(Rect(250, 200, 150, 60), Rect(100, 50, 600, 400), dpr=1.5) == (
        100.0,
        100.0,
        100.0,
        40.0,
    )
    assert normalize_selection_rect(200, 300, 100, 150, origin_x=10, origin_y=20, dpr=2.0) == Rect(
        220, 340, 200, 300
    )
    assert normalize_selection_rect(10, 10, 12, 12) is None


def test_settings_validation_and_main_helpers() -> None:
    cfg = validate_and_build_config(
        translator_provider="deepseek",
        api_base="https://api.deepseek.com",
        api_key="sk-123",
        model="deepseek-chat",
        source_lang="en",
        target_lang="zh",
        ocr_backend="windows",
        hotkey="Ctrl+Alt+T",
        capture_mode="active_window",
    )
    assert cfg.api_key == "sk-123"

    with pytest.raises(ValueError):
        validate_and_build_config(
            translator_provider="deepseek",
            api_base="",
            api_key="",
            model="deepseek-chat",
            source_lang="auto",
            target_lang="zh",
            ocr_backend="windows",
            hotkey="Ctrl+Alt+T",
            capture_mode="active_window",
        )

    with pytest.raises(ValueError):
        validate_and_build_config(
            translator_provider="deepseek",
            api_base="https://api.deepseek.com",
            api_key="",
            model="deepseek-chat",
            source_lang="auto",
            target_lang="zh",
            ocr_backend="windows",
            hotkey="Invalid++",
            capture_mode="active_window",
        )

    class BrokenStore:
        path = "broken.json"

        def load(self) -> AppConfig:
            raise ValueError("配置文件格式有误")

        def save(self, cfg: AppConfig) -> None:
            pass

    fallback_cfg, warning = app_main.load_config_safe(BrokenStore())
    assert isinstance(fallback_cfg, AppConfig)
    assert warning is not None and "broken.json" in warning

    assert app_main.detect_wayland_warning(platform="linux", env={"XDG_SESSION_TYPE": "wayland"}) is not None
    assert app_main.detect_wayland_warning(platform="linux", env={"XDG_SESSION_TYPE": "x11"}) is None
    assert app_main.detect_wayland_warning(platform="win32", env={"XDG_SESSION_TYPE": "wayland"}) is None

    # 确认 main 与 UI/Overlay 模块可无副作用导入
    for mod in (
        "main",
        "src.overlay.overlay_window",
        "src.overlay.region_selector",
        "src.ui.settings_dialog",
        "src.ui.tray",
    ):
        importlib.import_module(mod)
