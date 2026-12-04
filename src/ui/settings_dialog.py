"""中文设置面板：配置翻译 API、语言、热键、捕获模式与 OCR 后端，并持久化到 ConfigStore。"""
from __future__ import annotations

from dataclasses import fields as dataclass_fields
import sys
from typing import Any, Callable

from src.config.schema import AppConfig
from src.config.secrets import UNAVAILABLE, SecretStoreError
from src.config.settings import ConfigStore
from src.models.types import Hotkey

KEY_STATUS_SAVED = "saved"
KEY_STATUS_UNSET = "unset"
KEY_STATUS_UNAVAILABLE = "unavailable"

KEY_STATUS_LABELS: dict[str, str] = {
    KEY_STATUS_SAVED: "已保存（留空保持不变，输入新密钥覆盖，点“清除”删除）",
    KEY_STATUS_UNSET: "未设置（请输入 API Key）",
    KEY_STATUS_UNAVAILABLE: "凭据库不可用",
}

PROVIDER_OPTIONS: list[tuple[str, str]] = [
    ("deepseek", "DeepSeek（默认）"),
    ("openai", "OpenAI"),
    ("openai_compat", "OpenAI 兼容接口"),
    ("custom", "自定义提供商"),
]

PROVIDER_DEFAULTS: dict[str, tuple[str, str]] = {
    "deepseek": ("https://api.deepseek.com", "deepseek-chat"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}

SOURCE_LANG_OPTIONS: list[tuple[str, str]] = [
    ("auto", "自动检测 (auto)"),
    ("en", "英语 (en)"),
    ("ja", "日语 (ja)"),
    ("ko", "韩语 (ko)"),
    ("zh", "中文 (zh)"),
    ("fr", "法语 (fr)"),
    ("de", "德语 (de)"),
    ("es", "西班牙语 (es)"),
    ("ru", "俄语 (ru)"),
]

TARGET_LANG_OPTIONS: list[tuple[str, str]] = [
    ("zh", "简体中文 (zh)"),
    ("zh-TW", "繁体中文 (zh-TW)"),
    ("en", "英语 (en)"),
    ("ja", "日语 (ja)"),
    ("ko", "韩语 (ko)"),
]

CAPTURE_MODE_OPTIONS: list[tuple[str, str]] = [
    ("active_window", "前台活动窗口"),
    ("region", "鼠标框选区域"),
    ("fullscreen", "全屏（含副屏）"),
]

OCR_BACKEND_OPTIONS: list[tuple[str, str]] = [
    ("windows", "Windows 内置 OCR（离线免费，默认）"),
    ("paddle", "PaddleOCR（可选，CJK 增强）"),
    ("tesseract", "Tesseract OCR（跨平台回退）"),
]

DEFAULT_SETTINGS_HOTKEY = "Ctrl+Alt+S"
DEFAULT_FLOATING_BUTTON_ENABLED = True


def _parse_bool_flag(value: Any, *, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "on"}:
            return True
        if normalized in {"false", "0", "no", "off"}:
            return False
    return default


try:
    from PySide6.QtCore import Signal
    from PySide6.QtWidgets import (
        QCheckBox,
        QComboBox,
        QDialog,
        QDialogButtonBox,
        QFormLayout,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPushButton,
        QVBoxLayout,
    )

    from src.ui.help_dialog import show_help
    from src.ui.hotkey_edit import HotkeyEdit
    from src.ui.ocr_guidance import OcrInstallPanel

    _PYSIDE6_AVAILABLE = True
except ImportError:  # pragma: no cover - 无 Qt 环境下保持模块可导入
    _PYSIDE6_AVAILABLE = False
    QDialog = object  # type: ignore[misc, assignment]
    Signal = None  # type: ignore[misc, assignment]


def validate_and_build_config(
    *,
    translator_provider: str,
    api_base: str,
    api_key: str,
    model: str,
    source_lang: str,
    target_lang: str,
    ocr_backend: str,
    hotkey: str,
    capture_mode: str,
    settings_hotkey: str | None = None,
    floating_button_enabled: str | bool = DEFAULT_FLOATING_BUTTON_ENABLED,
) -> AppConfig:
    """校验表单输入并构造 AppConfig；非法字段抛出 ValueError。"""
    provider = translator_provider.strip() or "deepseek"
    base = api_base.strip()
    key = api_key.strip()
    model_name = model.strip()
    src_lang = source_lang.strip() or "auto"
    tgt_lang = target_lang.strip() or "zh"
    ocr = ocr_backend.strip() or "windows"
    hk_str = hotkey.strip()
    mode = capture_mode.strip() or "active_window"

    if not base:
        raise ValueError("API Base URL 不能为空。")
    if not model_name:
        raise ValueError("模型名称不能为空。")
    if not hk_str:
        raise ValueError("全局热键不能为空。")
    # 校验热键语法
    main_hk = Hotkey.parse(hk_str)
    if settings_hotkey is None:
        settings_hk_str = DEFAULT_SETTINGS_HOTKEY
        if main_hk == Hotkey.parse(DEFAULT_SETTINGS_HOTKEY):
            settings_hk_str = ""
    else:
        settings_hk_str = settings_hotkey.strip()
        if settings_hk_str:
            settings_hk = Hotkey.parse(settings_hk_str)
            if settings_hk == main_hk:
                raise ValueError("打开设置热键不能与主热键相同，请更换其他组合键。")
    if mode not in {"active_window", "region", "fullscreen"}:
        raise ValueError(f"不支持的捕获模式：{mode}")

    floating_enabled = _parse_bool_flag(floating_button_enabled, default=True)
    known_fields = {f.name for f in dataclass_fields(AppConfig)}
    kwargs: dict[str, Any] = dict(
        translator_provider=provider,
        api_base=base,
        api_key=key,
        model=model_name,
        source_lang=src_lang,
        target_lang=tgt_lang,
        ocr_backend=ocr,
        hotkey=hk_str,
        capture_mode=mode,
    )
    if "settings_hotkey" in known_fields:
        kwargs["settings_hotkey"] = settings_hk_str
    if "floating_button_enabled" in known_fields:
        kwargs["floating_button_enabled"] = floating_enabled
    cfg = AppConfig(**kwargs)
    if "settings_hotkey" not in known_fields:
        setattr(cfg, "settings_hotkey", settings_hk_str)
    if "floating_button_enabled" not in known_fields:
        setattr(cfg, "floating_button_enabled", floating_enabled)
    return cfg


class SettingsDialog(QDialog):  # type: ignore[misc]
    """中文设置对话框，支持读取与保存 AppConfig。"""

    if _PYSIDE6_AVAILABLE:
        config_saved = Signal(object)

    def __init__(
        self,
        config: AppConfig,
        config_store: ConfigStore | None = None,
        on_saved: Callable[[AppConfig], None] | None = None,
        parent: Any | None = None,
    ) -> None:
        if not _PYSIDE6_AVAILABLE:
            raise RuntimeError("未安装 PySide6，无法创建设置面板。")
        super().__init__(parent)
        self._config = config
        self._config_store = config_store
        self._on_saved = on_saved
        self._result_config: AppConfig | None = None
        self._key_status: str = KEY_STATUS_UNSET
        self._key_error: str | None = None
        self._clear_key_requested: bool = False
        self._api_key_edited: bool = False
        self._save_btn: Any | None = None

        self.setWindowTitle("屏幕实时翻译 - 设置")
        self.setMinimumWidth(480)
        self._build_ui()
        self._load_config(config)

    @property
    def result_config(self) -> AppConfig | None:
        return self._result_config

    @property
    def api_key_status(self) -> str:
        return self._key_status

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self._provider_combo = QComboBox(self)
        for value, label in PROVIDER_OPTIONS:
            self._provider_combo.addItem(label, value)
        self._provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow("翻译提供商：", self._provider_combo)

        self._api_base_edit = QLineEdit(self)
        self._api_base_edit.setPlaceholderText("例如 https://api.deepseek.com")
        form.addRow("API Base URL：", self._api_base_edit)

        key_container = QVBoxLayout()
        key_container.setSpacing(4)
        key_row = QHBoxLayout()
        self._api_key_edit = QLineEdit(self)
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_edit.setPlaceholderText("输入新 API Key（仅存于系统凭据库）")
        self._api_key_edit.textEdited.connect(self._on_api_key_edited)
        self._api_key_edit.textChanged.connect(self._update_session_action)
        self._toggle_key_btn = QPushButton("显示", self)
        self._toggle_key_btn.setFixedWidth(56)
        self._toggle_key_btn.setCheckable(True)
        self._toggle_key_btn.toggled.connect(self._on_toggle_key_visibility)
        self._clear_key_btn = QPushButton("清除", self)
        self._clear_key_btn.setFixedWidth(56)
        self._clear_key_btn.clicked.connect(self._on_clear_key_clicked)
        key_row.addWidget(self._api_key_edit)
        key_row.addWidget(self._toggle_key_btn)
        key_row.addWidget(self._clear_key_btn)
        key_container.addLayout(key_row)

        self._key_status_label = QLabel("", self)
        self._key_status_label.setWordWrap(True)
        key_container.addWidget(self._key_status_label)
        form.addRow("API Key：", key_container)

        self._model_edit = QLineEdit(self)
        self._model_edit.setPlaceholderText("例如 deepseek-chat")
        form.addRow("模型名称：", self._model_edit)

        self._source_lang_combo = QComboBox(self)
        for value, label in SOURCE_LANG_OPTIONS:
            self._source_lang_combo.addItem(label, value)
        form.addRow("源语言：", self._source_lang_combo)

        self._target_lang_combo = QComboBox(self)
        for value, label in TARGET_LANG_OPTIONS:
            self._target_lang_combo.addItem(label, value)
        form.addRow("目标语言：", self._target_lang_combo)

        self._hotkey_edit = HotkeyEdit(self)
        form.addRow("热键（按键录制）：", self._hotkey_edit)

        self._settings_hotkey_edit = HotkeyEdit(self)
        form.addRow("打开设置热键：", self._settings_hotkey_edit)

        self._floating_button_checkbox = QCheckBox("显示悬浮窗", self)
        form.addRow("悬浮窗：", self._floating_button_checkbox)

        self._capture_mode_combo = QComboBox(self)
        for value, label in CAPTURE_MODE_OPTIONS:
            self._capture_mode_combo.addItem(label, value)
        form.addRow("捕获模式：", self._capture_mode_combo)

        self._ocr_backend_combo = QComboBox(self)
        for value, label in OCR_BACKEND_OPTIONS:
            self._ocr_backend_combo.addItem(label, value)
        form.addRow("OCR 后端：", self._ocr_backend_combo)

        self._ocr_guide = OcrInstallPanel(self)
        self._ocr_guide.browser.setFixedHeight(150)
        form.addRow(self._ocr_guide)
        self._ocr_backend_combo.currentIndexChanged.connect(self._show_ocr_guide)
        self._show_ocr_guide()

        root.addLayout(form)

        tip = QLabel("提示：保存后新配置立即生效；API Key 仅保存在系统凭据库中，不写入配置文件或日志。", self)
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #64748b; font-size: 12px;")
        root.addWidget(tip)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save_btn is not None:
            save_btn.setText("保存")
        self._save_btn = save_btn
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText("取消")
        help_button = buttons.addButton("查看使用说明", QDialogButtonBox.ButtonRole.HelpRole)
        help_button.clicked.connect(lambda: show_help(self))
        buttons.accepted.connect(self._on_save_clicked)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _show_ocr_guide(self) -> None:
        backend = self._ocr_backend_combo.currentData()
        if backend in ("auto", "windows") and sys.platform != "win32":
            backend = "tesseract"
        self._ocr_guide.set_backend(backend)

    @staticmethod
    def _select_combo_data(combo: Any, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        else:
            combo.addItem(value, value)
            combo.setCurrentIndex(combo.count() - 1)

    def _query_key_status(self, provider: str) -> tuple[str, str | None]:
        if self._config_store is None:
            return (KEY_STATUS_SAVED if self._config.api_key else KEY_STATUS_UNSET), None
        try:
            stored = self._config_store.read_api_key(provider)
        except SecretStoreError as exc:
            return KEY_STATUS_UNAVAILABLE, str(exc) or UNAVAILABLE
        return (KEY_STATUS_SAVED if stored else KEY_STATUS_UNSET), None

    def _apply_key_status(self, status: str, error_detail: str | None = None) -> None:
        self._key_status = status
        self._key_error = error_detail
        self._clear_key_btn.setEnabled(status == KEY_STATUS_SAVED)
        if self._save_btn is not None:
            self._save_btn.setText("仅本次使用" if status == KEY_STATUS_UNAVAILABLE else "保存")
            self._save_btn.setEnabled(status != KEY_STATUS_UNAVAILABLE)
        if status == KEY_STATUS_SAVED:
            self._key_status_label.setText(f"状态：{KEY_STATUS_LABELS[KEY_STATUS_SAVED]}")
            self._key_status_label.setStyleSheet("color: #15803d; font-size: 12px;")
            self._api_key_edit.setPlaceholderText("已保存，留空保持不变或输入新 API Key 覆盖")
        elif status == KEY_STATUS_UNSET:
            self._key_status_label.setText(f"状态：{KEY_STATUS_LABELS[KEY_STATUS_UNSET]}")
            self._key_status_label.setStyleSheet("color: #64748b; font-size: 12px;")
            self._api_key_edit.setPlaceholderText("请输入 API Key（保存至系统凭据库）")
        else:
            self._key_status_label.setStyleSheet("color: #b45309; font-size: 12px;")
            self._api_key_edit.setPlaceholderText("输入 API Key，仅本次运行有效，不会保存")
            self._update_session_action(self._api_key_edit.text())

    def _update_session_action(self, text: str) -> None:
        if self._key_status != KEY_STATUS_UNAVAILABLE:
            return
        entered = bool(text.strip())
        if self._save_btn is not None:
            self._save_btn.setEnabled(entered)
        if entered:
            hint = "点“仅本次使用”应用更改，不会保存。"
        elif self._config.api_key and self._provider_combo.currentData() == self._config.translator_provider:
            hint = "当前运行已有可用密钥；可输入新密钥临时替换。"
        else:
            hint = "输入密钥后可仅本次使用。"
        self._key_status_label.setText(f"{self._key_error or UNAVAILABLE} {hint}")

    def _refresh_key_status(self) -> None:
        provider = str(self._provider_combo.currentData() or self._config.translator_provider or "deepseek")
        status, error_detail = self._query_key_status(provider)
        self._apply_key_status(status, error_detail)

    def _load_config(self, cfg: AppConfig) -> None:
        self._provider_combo.blockSignals(True)
        self._select_combo_data(self._provider_combo, cfg.translator_provider)
        self._provider_combo.blockSignals(False)
        self._api_base_edit.setText(cfg.api_base)
        # 安全约束：打开设置面板绝不回填明文 API Key。
        self._api_key_edit.clear()
        self._clear_key_requested = False
        self._api_key_edited = False
        self._model_edit.setText(cfg.model)
        self._select_combo_data(self._source_lang_combo, cfg.source_lang)
        self._select_combo_data(self._target_lang_combo, cfg.target_lang)
        self._hotkey_edit.setText(cfg.hotkey)
        settings_hk = getattr(cfg, "settings_hotkey", DEFAULT_SETTINGS_HOTKEY)
        self._settings_hotkey_edit.setText(str(settings_hk) if settings_hk is not None else "")
        floating_enabled = getattr(cfg, "floating_button_enabled", DEFAULT_FLOATING_BUTTON_ENABLED)
        self._floating_button_checkbox.setChecked(_parse_bool_flag(floating_enabled, default=True))
        self._select_combo_data(self._capture_mode_combo, cfg.capture_mode)
        self._select_combo_data(self._ocr_backend_combo, cfg.ocr_backend)
        self._refresh_key_status()

    def _on_provider_changed(self) -> None:
        provider = str(self._provider_combo.currentData() or "")
        if provider in PROVIDER_DEFAULTS:
            default_base, default_model = PROVIDER_DEFAULTS[provider]
            if not self._api_base_edit.text().strip() or self._api_base_edit.text().strip() in {
                v[0] for v in PROVIDER_DEFAULTS.values()
            }:
                self._api_base_edit.setText(default_base)
            if not self._model_edit.text().strip() or self._model_edit.text().strip() in {
                v[1] for v in PROVIDER_DEFAULTS.values()
            }:
                self._model_edit.setText(default_model)
        # An unsaved key belongs to the provider for which it was entered.
        self._api_key_edit.clear()
        self._clear_key_requested = False
        self._api_key_edited = False
        self._refresh_key_status()

    def _on_api_key_edited(self, text: str) -> None:
        self._api_key_edited = True
        if text.strip():
            self._clear_key_requested = False
        elif self._key_status == KEY_STATUS_SAVED:
            self._clear_key_requested = True
            self._key_status_label.setText("状态：已清空输入框，点击“保存”后将从系统凭据库删除 API Key")
            self._key_status_label.setStyleSheet("color: #b45309; font-size: 12px;")

    def _on_clear_key_clicked(self) -> None:
        self._api_key_edit.clear()
        self._api_key_edited = True
        self._clear_key_requested = True
        self._key_status_label.setText("状态：将在点击“保存”后从系统凭据库删除已保存的 API Key")
        self._key_status_label.setStyleSheet("color: #b45309; font-size: 12px;")

    def _on_toggle_key_visibility(self, checked: bool) -> None:
        if checked:
            self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self._toggle_key_btn.setText("隐藏")
        else:
            self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._toggle_key_btn.setText("显示")

    def _resolve_api_key_for_save(self, provider: str) -> str:
        entered = self._api_key_edit.text().strip()
        if entered:
            return entered
        if self._clear_key_requested or self._api_key_edited:
            return ""
        if self._key_status == KEY_STATUS_SAVED:
            if self._config_store is not None:
                return self._config_store.read_api_key(provider) or ""
            return self._config.api_key
        return ""

    def build_config(self) -> AppConfig:
        provider = str(self._provider_combo.currentData() or "deepseek")
        return validate_and_build_config(
            translator_provider=provider,
            api_base=self._api_base_edit.text(),
            api_key=self._resolve_api_key_for_save(provider),
            model=self._model_edit.text(),
            source_lang=str(self._source_lang_combo.currentData() or "auto"),
            target_lang=str(self._target_lang_combo.currentData() or "zh"),
            ocr_backend=str(self._ocr_backend_combo.currentData() or "windows"),
            hotkey=self._hotkey_edit.text(),
            capture_mode=str(self._capture_mode_combo.currentData() or "active_window"),
            settings_hotkey=self._settings_hotkey_edit.text(),
            floating_button_enabled=self._floating_button_checkbox.isChecked(),
        )

    def _on_save_clicked(self) -> None:
        session_only = self._key_status == KEY_STATUS_UNAVAILABLE
        if session_only and not self._api_key_edit.text().strip():
            return
        try:
            new_cfg = self.build_config()
        except ValueError as exc:
            QMessageBox.warning(self, "配置校验失败", str(exc))
            return
        except SecretStoreError as exc:
            self._apply_key_status(KEY_STATUS_UNAVAILABLE, str(exc))
            QMessageBox.critical(self, "凭据库不可用", str(exc))
            return

        if not session_only and self._config_store is not None:
            try:
                self._config_store.save(new_cfg)
            except SecretStoreError as exc:
                self._apply_key_status(KEY_STATUS_UNAVAILABLE, f"凭据库保存失败：{exc}")
                QMessageBox.critical(self, "凭据库保存失败", str(exc))
                return
            except Exception as exc:
                self._key_status_label.setText(f"状态：保存失败（{exc}）")
                self._key_status_label.setStyleSheet("color: #b91c1c; font-size: 12px;")
                QMessageBox.critical(self, "保存失败", f"无法写入配置文件：{exc}")
                return

        self._config = new_cfg
        self._api_key_edit.clear()
        self._clear_key_requested = False
        self._api_key_edited = False
        if not session_only:
            self._apply_key_status(KEY_STATUS_SAVED if new_cfg.api_key else KEY_STATUS_UNSET)
        self._result_config = new_cfg
        if self._on_saved is not None:
            self._on_saved(new_cfg)
        if _PYSIDE6_AVAILABLE:
            self.config_saved.emit(new_cfg)
        self.accept()
