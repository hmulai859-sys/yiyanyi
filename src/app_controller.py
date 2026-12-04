"""主控状态机：串起 hotkey / capture / ocr / translator / overlay / config。"""
from __future__ import annotations

import logging
import threading
from typing import Any, Callable

from src.config.schema import AppConfig
from src.models.types import CapturedImage, Hotkey, Rect, TranslatedBlock

logger = logging.getLogger(__name__)

STATE_IDLE = "idle"
STATE_CAPTURING = "capturing"
STATE_OCR = "ocr"
STATE_TRANSLATING = "translating"
STATE_RENDERING = "rendering"

_OVERLAY_ESCAPE = Hotkey(modifiers=(), key="esc")
_MAIN_HOTKEY_ID = 1
_OVERLAY_HOTKEY_ID = 2  # 主热键使用 ID 1，覆盖层 Esc 使用 ID 2。
_SETTINGS_HOTKEY_ID = 3  # 打开设置热键使用 ID 3。


def _sanitize_error(message: str, api_key: str) -> str:
    """移除错误文案中可能包含的 API Key，避免泄露到日志或气泡提示。"""
    cleaned = message.strip() or "发生未知错误"
    secret = (api_key or "").strip()
    if secret and secret in cleaned:
        cleaned = cleaned.replace(secret, "***")
    return cleaned


class AppController:
    """状态机：idle → capturing → ocr → translating → rendering → idle。

    构造函数注入各接口实例，保持对具体实现零依赖，便于在无 GUI 环境下测试。
    """

    def __init__(
        self,
        cfg: AppConfig,
        hotkey_manager: Any,
        capture: Any,
        ocr: Any,
        translator: Any,
        overlay: Any,
        *,
        region_selector: Any | None = None,
        notifier: Any | None = None,
        ui_dispatcher: Callable[[Callable[[], None]], None] | None = None,
        ocr_factory: Callable[[str], Any] | None = None,
        translator_factory: Callable[[AppConfig], Any] | None = None,
        on_state_change: Callable[[str], None] | None = None,
        on_settings: Callable[[], None] | None = None,
    ) -> None:
        self._cfg = cfg
        self._hotkey_manager = hotkey_manager
        self._capture = capture
        self._ocr = ocr
        self._translator = translator
        self._overlay = overlay
        self._region_selector = region_selector
        self._notifier = notifier
        self._ui_dispatcher: Callable[[Callable[[], None]], None] = ui_dispatcher or (lambda fn: fn())
        self._ocr_factory = ocr_factory
        self._translator_factory = translator_factory
        self._on_state_change = on_state_change
        self._on_settings = on_settings

        self._lock = threading.RLock()
        self._state: str = STATE_IDLE
        self._overlay_visible: bool = False
        self._generation: int = 0
        self._worker_thread: threading.Thread | None = None
        self._registered_hotkey: Hotkey | None = None
        self._registered_settings_hotkey: Hotkey | None = None
        self._escape_registered = False

    @property
    def config(self) -> AppConfig:
        return self._cfg

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def is_overlay_visible(self) -> bool:
        with self._lock:
            return self._overlay_visible

    def _dispatch_ui(self, fn: Callable[[], None]) -> None:
        self._ui_dispatcher(fn)

    def _set_state(self, new_state: str, *, active: bool | None = None) -> None:
        with self._lock:
            self._state = new_state
            is_active = self._overlay_visible if active is None else active
        if self._notifier is not None:
            try:
                self._notifier.set_state(new_state, active=is_active)
            except Exception:  # pragma: no cover - 托盘异常不影响状态机
                logger.exception("更新托盘状态失败")
        if self._on_state_change is not None:
            self._on_state_change(new_state)

    def _notify(self, title: str, message: str, *, is_error: bool = False) -> None:
        safe_msg = _sanitize_error(message, self._cfg.api_key)
        if is_error:
            logger.warning("%s: %s", title, safe_msg)
        else:
            logger.info("%s: %s", title, safe_msg)
        if self._notifier is not None:
            try:
                self._notifier.show_message(title, safe_msg, is_error=is_error)
            except Exception:  # pragma: no cover - 托盘异常不影响状态机
                logger.exception("显示状态提示失败")

    def start(self) -> None:
        """注册全局热键并进入待机状态。"""
        self._register_hotkey_from_config(self._cfg)
        if self._on_settings is not None:
            self._register_settings_hotkey_from_config(self._cfg)
        self._set_state(STATE_IDLE, active=False)

    def stop(self) -> None:
        """停止运行中的任务、隐藏覆盖层并注销全部全局热键。"""
        self._cancel_and_hide()
        try:
            self._hotkey_manager.unregister_all()
        except Exception:
            logger.exception("注销热键失败")
        self._registered_hotkey = None
        self._registered_settings_hotkey = None

    def _register_hotkey_from_config(self, cfg: AppConfig) -> None:
        try:
            hotkey = Hotkey.parse(cfg.hotkey)
            if self._registered_settings_hotkey is not None and hotkey == self._registered_settings_hotkey:
                self._registered_hotkey = None
                self._notify(
                    "热键冲突",
                    f"主翻译热键 {cfg.hotkey} 与打开设置热键相同，已跳过注册；请修改其中一个热键。",
                    is_error=True,
                )
                return
            if hotkey == _OVERLAY_ESCAPE:
                self._unregister_overlay_escape()  # 用户主动选择 Esc 作主热键时，不重复占用。
            self._hotkey_manager.register(hotkey, self.toggle, hotkey_id=_MAIN_HOTKEY_ID)
            self._registered_hotkey = hotkey
        except Exception as exc:
            self._registered_hotkey = None
            self._notify("热键注册失败", f"无法注册热键 {cfg.hotkey}：{exc}", is_error=True)

    def _register_settings_hotkey_from_config(self, cfg: AppConfig) -> None:
        raw = (cfg.settings_hotkey or "").strip()
        if not raw:
            self._registered_settings_hotkey = None
            return
        try:
            hotkey = Hotkey.parse(raw)
            if self._registered_hotkey is not None and hotkey == self._registered_hotkey:
                self._registered_settings_hotkey = None
                self._notify(
                    "设置热键冲突",
                    f"打开设置热键 {cfg.settings_hotkey} 与主翻译热键相同，已跳过注册；请修改其中一个热键。",
                    is_error=True,
                )
                return
            if hotkey == _OVERLAY_ESCAPE:
                self._unregister_overlay_escape()  # 用户主动选择 Esc 作设置热键时，不重复占用。
            self._hotkey_manager.register(hotkey, self.open_settings, hotkey_id=_SETTINGS_HOTKEY_ID)
            self._registered_settings_hotkey = hotkey
        except Exception as exc:
            self._registered_settings_hotkey = None
            self._notify("设置热键注册失败", f"无法注册打开设置热键 {cfg.settings_hotkey}：{exc}", is_error=True)

    def open_settings(self) -> None:
        """设置热键回调入口（支持跨线程调用）：在 UI 线程打开设置窗口。"""
        if self._on_settings is not None:
            self._dispatch_ui(self._on_settings)

    def update_config(self, new_cfg: AppConfig) -> None:
        """应用新配置：热更新热键、OCR 后端与翻译器实例。"""
        old_cfg = self._cfg
        self._cfg = new_cfg

        main_changed = new_cfg.hotkey != old_cfg.hotkey or self._registered_hotkey is None
        settings_changed = self._on_settings is not None and (
            new_cfg.settings_hotkey != old_cfg.settings_hotkey
            or (bool((new_cfg.settings_hotkey or "").strip()) and self._registered_settings_hotkey is None)
        )

        if main_changed and self._registered_hotkey is not None:
            try:
                self._hotkey_manager.unregister(self._registered_hotkey)
            except Exception:
                logger.exception("注销旧热键失败")
            self._registered_hotkey = None

        if settings_changed and self._registered_settings_hotkey is not None:
            try:
                self._hotkey_manager.unregister(self._registered_settings_hotkey)
            except Exception:
                logger.exception("注销旧设置热键失败")
            self._registered_settings_hotkey = None

        if main_changed:
            self._register_hotkey_from_config(new_cfg)
        if settings_changed:
            self._register_settings_hotkey_from_config(new_cfg)
        if (main_changed or settings_changed) and self.is_overlay_visible:
            self._register_overlay_escape(self._generation)

        if self._ocr_factory is not None and new_cfg.ocr_backend != old_cfg.ocr_backend:
            try:
                self._ocr = self._ocr_factory(new_cfg.ocr_backend)
            except Exception as exc:
                self._notify("OCR 后端切换失败", str(exc), is_error=True)

        translator_changed = (
            new_cfg.translator_provider != old_cfg.translator_provider
            or new_cfg.api_base != old_cfg.api_base
            or new_cfg.api_key != old_cfg.api_key
            or new_cfg.model != old_cfg.model
        )
        if self._translator_factory is not None and translator_changed:
            try:
                self._translator = self._translator_factory(new_cfg)
            except Exception as exc:
                self._notify("翻译器更新失败", str(exc), is_error=True)

    def toggle(self) -> None:
        """热键与托盘回调入口（支持跨线程调用）：一键开启 / 关闭翻译。"""
        self._dispatch_ui(self._toggle_on_ui_thread)

    def _toggle_on_ui_thread(self) -> None:
        with self._lock:
            busy = self._state != STATE_IDLE
            visible = self._overlay_visible

        if busy or visible:
            self._cancel_and_hide()
            return

        selected_rect: Rect | None = None
        if self._cfg.capture_mode == "region":
            if self._region_selector is None:
                self._notify("区域框选不可用", "未初始化区域框选组件，请切换为活动窗口或全屏模式。", is_error=True)
                self._set_state(STATE_IDLE, active=False)
                return
            try:
                self._overlay.hide()
                selected_rect = self._region_selector.select_region()
            except Exception as exc:
                self._notify("区域框选失败", str(exc), is_error=True)
                self._set_state(STATE_IDLE, active=False)
                return
            if selected_rect is None:
                self._set_state(STATE_IDLE, active=False)
                return

        with self._lock:
            self._generation += 1
            generation = self._generation

        self._set_state(STATE_CAPTURING, active=False)
        worker = threading.Thread(
            target=self._worker_entry,
            args=(generation, selected_rect),
            name=f"translate-worker-{generation}",
            daemon=True,
        )
        with self._lock:
            self._worker_thread = worker
        worker.start()

    def _register_overlay_escape(self, generation: int) -> None:
        if (
            self._escape_registered
            or self._registered_hotkey == _OVERLAY_ESCAPE
            or self._registered_settings_hotkey == _OVERLAY_ESCAPE
        ):
            return

        def close_if_current() -> None:
            # 注销前入队的 Esc 不能误关下一次翻译，更不能像 toggle 一样开启翻译。
            if self._is_current(generation) and self.is_overlay_visible:
                self._cancel_and_hide()

        try:
            self._hotkey_manager.register(_OVERLAY_ESCAPE, lambda: self._dispatch_ui(close_if_current),
                                          hotkey_id=_OVERLAY_HOTKEY_ID)
            self._escape_registered = True
        except Exception:
            logger.warning("无法注册 Esc，可用主热键或托盘关闭译文。")

    def _unregister_overlay_escape(self) -> None:
        if self._escape_registered:
            try:
                self._hotkey_manager.unregister(_OVERLAY_ESCAPE)
                self._escape_registered = False
            except Exception:
                logger.exception("注销覆盖层 Esc 失败")

    def _cancel_and_hide(self) -> None:
        with self._lock:
            self._generation += 1
            self._overlay_visible = False
        self._unregister_overlay_escape()
        try:
            try:
                self._overlay.clear()
            finally:
                self._overlay.hide()
        except Exception:
            logger.exception("关闭覆盖层失败")
        self._set_state(STATE_IDLE, active=False)

    def _is_current(self, generation: int) -> bool:
        with self._lock:
            return self._generation == generation

    def _capture_screen(self, selected_rect: Rect | None = None) -> CapturedImage:
        mode = self._cfg.capture_mode
        if mode == "region":
            if selected_rect is None:
                raise ValueError("区域模式下缺少选区坐标。")
            return self._capture.capture_rect(selected_rect)
        if mode == "fullscreen":
            return self._capture.capture_fullscreen()
        if mode == "active_window":
            return self._capture.capture_active_window()
        raise ValueError(f"不支持的捕获模式：{mode}")

    def _run_pipeline(self, selected_rect: Rect | None = None) -> list[TranslatedBlock]:
        """同步执行 截图 → OCR → 翻译 → 组装译文块。"""
        _, blocks = self._execute_pipeline(generation=None, selected_rect=selected_rect)
        return blocks

    def _execute_pipeline(
        self,
        generation: int | None,
        selected_rect: Rect | None = None,
    ) -> tuple[CapturedImage, list[TranslatedBlock]]:
        cfg = self._cfg
        captured = self._capture_screen(selected_rect)
        if generation is not None and not self._is_current(generation):
            return captured, []

        if generation is not None:
            self._dispatch_ui(lambda: self._is_current(generation) and self._set_state(STATE_OCR, active=False))

        languages = [cfg.source_lang] if cfg.source_lang else ["auto"]
        ocr_result = self._ocr.recognize(captured, languages)
        valid_blocks = [b for b in ocr_result.blocks if b.text and b.text.strip()]
        if not valid_blocks:
            return captured, []

        if generation is not None and not self._is_current(generation):
            return captured, []

        if generation is not None:
            self._dispatch_ui(
                lambda: self._is_current(generation) and self._set_state(STATE_TRANSLATING, active=False)
            )

        texts = [b.text for b in valid_blocks]
        translated_texts = self._translator.translate_batch(texts, cfg.source_lang, cfg.target_lang)
        if len(translated_texts) != len(valid_blocks):
            raise ValueError(
                f"翻译返回数量与 OCR 文本块不一致（期望 {len(valid_blocks)}，实际 {len(translated_texts)}）。"
            )

        translated_blocks = [
            TranslatedBlock(
                source_text=block.text,
                translated_text=translated,
                rect=block.rect,
            )
            for block, translated in zip(valid_blocks, translated_texts)
        ]
        return captured, translated_blocks

    def _worker_entry(self, generation: int, selected_rect: Rect | None) -> None:
        try:
            captured, blocks = self._execute_pipeline(generation=generation, selected_rect=selected_rect)
            if not self._is_current(generation):
                return

            def _finish_render() -> None:
                if not self._is_current(generation):
                    return
                if not blocks:
                    self._cancel_and_hide()
                    self._notify("屏幕实时翻译", "未识别到可翻译的文字。", is_error=False)
                    return
                try:
                    self._set_state(STATE_RENDERING, active=False)
                    self._overlay.set_target_rect(captured.rect)
                    self._overlay.render(blocks)
                    self._overlay.show()
                    with self._lock:
                        self._overlay_visible = True
                    # 先注册 Esc 再通告就绪：若状态回调抛异常，except 分支负责注销，
                    # 否则 Esc 会滞留占用，抢走用户在其他程序里的按键。
                    self._register_overlay_escape(generation)
                    self._set_state(STATE_IDLE, active=True)
                except Exception as render_exc:
                    with self._lock:
                        self._overlay_visible = False
                    self._unregister_overlay_escape()
                    self._set_state(STATE_IDLE, active=False)
                    self._notify("渲染失败", str(render_exc), is_error=True)

            self._dispatch_ui(_finish_render)
        except Exception as exc:
            error_text = _sanitize_error(str(exc), self._cfg.api_key)

            def _finish_error() -> None:
                if not self._is_current(generation):
                    return
                with self._lock:
                    self._overlay_visible = False
                try:
                    self._overlay.clear()
                    self._overlay.hide()
                except Exception:
                    logger.exception("异常清理覆盖层失败")
                self._set_state(STATE_IDLE, active=False)
                self._notify("翻译失败", error_text, is_error=True)

            self._dispatch_ui(_finish_error)

    def wait_for_idle(self, timeout: float = 5.0) -> bool:
        """等待后台工作线程结束（主要用于测试与优雅退出）。"""
        with self._lock:
            worker = self._worker_thread
        if worker is not None and worker.is_alive():
            worker.join(timeout=timeout)
            return not worker.is_alive()
        return True
