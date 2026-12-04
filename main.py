"""程序入口：组装配置、平台工厂、覆盖层、系统托盘与主控状态机并启动 Qt 事件循环。"""
from __future__ import annotations

import logging
import os
import sys
from typing import Any, Callable

from src.app_controller import AppController
from src.config.schema import AppConfig
from src.config.secrets import UNAVAILABLE, SecretStoreError
from src.config.settings import ConfigStore, JsonConfigStore, default_config_path
from src.overlay.overlay_window import QtOverlayWindow
from src.overlay.region_selector import QtRegionSelector
from src.platform_factory import (
    create_capture_backend,
    create_hotkey_manager,
    create_ocr_engine,
    create_translator,
)
from src.ui.floating_button import FloatingButton
from src.ui.settings_dialog import SettingsDialog
from src.ui.tray import TrayController

logger = logging.getLogger(__name__)


def load_config_safe(store: ConfigStore) -> tuple[AppConfig, str | None]:
    """安全读取配置：文件损坏时回退默认配置并返回提示文本，不覆盖原文件。"""
    try:
        return store.load(), None
    except ValueError as exc:
        path = getattr(store, "path", default_config_path())
        return AppConfig(), f"{exc}（配置文件：{path}，当前已临时使用默认配置）"


def detect_wayland_warning(
    platform: str | None = None,
    env: dict[str, str] | None = None,
) -> str | None:
    """在 Linux Wayland 会话下返回兼容性提示，其余环境返回 None。"""
    plat = sys.platform if platform is None else platform
    if not plat.startswith("linux"):
        return None
    environ = os.environ if env is None else env
    session_type = environ.get("XDG_SESSION_TYPE", "").strip().lower()
    wayland_display = environ.get("WAYLAND_DISPLAY", "").strip()
    if session_type == "wayland" or wayland_display:
        return "检测到 Linux Wayland 会话：全局热键与区域框选目前仅原生支持 X11，建议切换至 X11 会话或通过托盘菜单触发。"
    return None


def build_startup_api_key_notice(
    store: ConfigStore,
    cfg: AppConfig,
) -> tuple[str, str, bool] | None:
    """查询系统凭据库中的 API Key 状态，返回 (标题, 内容, 是否错误) 或 None。"""
    try:
        stored_key = store.read_api_key(cfg.translator_provider)
    except SecretStoreError as exc:
        detail = str(exc) or UNAVAILABLE
        return (
            "系统凭据库不可用",
            f"{detail}请检查系统凭据管理器状态后再配置 API Key。",
            True,
        )
    if stored_key is None:
        return (
            "屏幕实时翻译已启动",
            f"请先在托盘右键「设置…」中填写 API Key，然后按 {cfg.hotkey} 开启翻译。",
            False,
        )
    return None


def collect_startup_notices(
    store: ConfigStore,
    cfg: AppConfig,
    *,
    config_warning: str | None = None,
    wayland_warning: str | None = None,
) -> list[tuple[str, str, bool]]:
    """汇总启动时需要向用户展示的托盘提示（配置异常、凭据库警告、平台兼容与 Key 状态）。"""
    notices: list[tuple[str, str, bool]] = []
    if config_warning:
        notices.append(("配置文件异常", config_warning, True))
    store_warning = getattr(store, "warning", None)
    if store_warning:
        notices.append(("凭据库与配置提示", store_warning, True))
    if wayland_warning:
        notices.append(("平台兼容性提示", wayland_warning, False))
    else:
        key_notice = build_startup_api_key_notice(store, cfg)
        if key_notice is not None:
            notices.append(key_notice)
    return notices


def _create_qt_dispatcher() -> Any:
    """创建跨线程安全派发器，将后台线程与热键线程回调切回 Qt 主线程执行。"""
    from PySide6.QtCore import QObject, Qt, Signal, Slot

    class _QtUiDispatcher(QObject):
        _invoke = Signal(object)

        def __init__(self) -> None:
            super().__init__()
            self._invoke.connect(self._run, Qt.ConnectionType.AutoConnection)

        @Slot(object)
        def _run(self, fn: Callable[[], None]) -> None:
            fn()

        def dispatch(self, fn: Callable[[], None]) -> None:
            self._invoke.emit(fn)

    return _QtUiDispatcher()


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def main(argv: list[str] | None = None) -> int:
    """组装全部组件并运行 Qt 事件循环。"""
    configure_logging()
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:
        raise RuntimeError("未安装 PySide6，请先执行 `pip install -r requirements.txt`。") from exc

    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("ScreenTranslator")
    app.setQuitOnLastWindowClosed(False)

    store = JsonConfigStore()
    cfg, config_warning = load_config_safe(store)

    capture = create_capture_backend()
    hotkey_manager = create_hotkey_manager()
    ocr_engine = create_ocr_engine(cfg.ocr_backend)
    translator = create_translator(cfg)

    overlay = QtOverlayWindow()
    region_selector = QtRegionSelector()
    dispatcher = _create_qt_dispatcher()

    controller_ref: list[AppController] = []
    settings_dialog_ref: list[SettingsDialog | None] = [None]

    def _is_floating_enabled(config: AppConfig) -> bool:
        raw = getattr(config, "floating_button_enabled", "true")
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() not in {"false", "0", "no", "off"}

    def _initial_floating_pos(config: AppConfig) -> tuple[int, int] | None:
        pos_raw = getattr(config, "floating_button_pos", "")
        if isinstance(pos_raw, str) and "," in pos_raw:
            parts = pos_raw.split(",", 1)
            try:
                return (int(parts[0].strip()), int(parts[1].strip()))
            except ValueError:
                pass
        x_raw = getattr(config, "floating_button_x", None)
        y_raw = getattr(config, "floating_button_y", None)
        if x_raw not in (None, "") and y_raw not in (None, ""):
            try:
                return (int(x_raw), int(y_raw))
            except (TypeError, ValueError):
                pass
        return None

    def _save_config_quietly(config: AppConfig) -> None:
        try:
            store.save(config)
        except Exception:
            logger.exception("保存悬浮窗配置失败")

    def _on_toggle() -> None:
        if controller_ref:
            controller_ref[0].toggle()

    def _apply_floating_visibility(visible: bool, *, persist: bool = False) -> None:
        if visible:
            floating_button.show()
        else:
            floating_button.hide()
        tray.set_floating_checked(visible)
        if persist and controller_ref:
            current_cfg = controller_ref[0].config
            current_val = getattr(current_cfg, "floating_button_enabled", "true")
            setattr(
                current_cfg,
                "floating_button_enabled",
                visible if isinstance(current_val, bool) else ("true" if visible else "false"),
            )
            _save_config_quietly(current_cfg)

    def _on_floating_position_changed(x: int, y: int) -> None:
        if not controller_ref:
            return
        current_cfg = controller_ref[0].config
        if hasattr(current_cfg, "floating_button_pos"):
            setattr(current_cfg, "floating_button_pos", f"{x},{y}")
            _save_config_quietly(current_cfg)
        elif hasattr(current_cfg, "floating_button_x") and hasattr(current_cfg, "floating_button_y"):
            x_val = getattr(current_cfg, "floating_button_x")
            y_val = getattr(current_cfg, "floating_button_y")
            setattr(current_cfg, "floating_button_x", x if isinstance(x_val, int) else str(x))
            setattr(current_cfg, "floating_button_y", y if isinstance(y_val, int) else str(y))
            _save_config_quietly(current_cfg)

    def _on_config_saved(new_cfg: AppConfig) -> None:
        if controller_ref:
            controller_ref[0].update_config(new_cfg)
        _apply_floating_visibility(_is_floating_enabled(new_cfg), persist=False)

    def _on_settings() -> None:
        if not controller_ref:
            return
        existing = settings_dialog_ref[0]
        if existing is not None and existing.isVisible():
            existing.raise_()
            existing.activateWindow()
            return
        dialog = SettingsDialog(
            controller_ref[0].config,
            config_store=store,
            on_saved=_on_config_saved,
        )
        settings_dialog_ref[0] = dialog
        try:
            dialog.exec()
        finally:
            settings_dialog_ref[0] = None

    def _on_quit() -> None:
        if controller_ref:
            controller_ref[0].stop()
        floating_button.hide()
        tray.hide()
        app.quit()

    floating_visible = _is_floating_enabled(cfg)
    floating_button = FloatingButton(
        on_click=_on_toggle,
        on_hide=lambda: _apply_floating_visibility(False, persist=True),
        on_open_settings=_on_settings,
        on_position_changed=_on_floating_position_changed,
        initial_position=_initial_floating_pos(cfg),
    )

    tray = TrayController(
        on_toggle=_on_toggle,
        on_settings=_on_settings,
        on_quit=_on_quit,
        on_toggle_floating=lambda checked: _apply_floating_visibility(checked, persist=True),
        floating_visible=floating_visible,
    )

    controller = AppController(
        cfg=cfg,
        hotkey_manager=hotkey_manager,
        capture=capture,
        ocr=ocr_engine,
        translator=translator,
        overlay=overlay,
        region_selector=region_selector,
        notifier=tray,
        ui_dispatcher=dispatcher.dispatch,
        ocr_factory=create_ocr_engine,
        translator_factory=create_translator,
        on_state_change=lambda state: floating_button.set_busy(state != "idle"),
        on_settings=_on_settings,
    )
    controller_ref.append(controller)

    app.aboutToQuit.connect(controller.stop)
    tray.show()
    if floating_visible:
        floating_button.show()
    controller.start()

    wayland_warning = detect_wayland_warning()
    for title, message, is_error in collect_startup_notices(
        store,
        cfg,
        config_warning=config_warning,
        wayland_warning=wayland_warning,
    ):
        if is_error:
            logger.warning("%s: %s", title, message)
        tray.show_message(title, message, is_error=is_error)

    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
