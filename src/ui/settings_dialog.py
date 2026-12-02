"""中文设置面板：配置翻译 API、语言、热键、捕获模式与 OCR 后端，并持久化到 ConfigStore。"""
from __future__ import annotations

from typing import Any, Callable

from src.config.schema import AppConfig
from src.config.settings import ConfigStore
from src.models.types import Hotkey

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

try:
    from PySide6.QtCore import Signal
    from PySide6.QtWidgets import (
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
    Hotkey.parse(hk_str)
    if mode not in {"active_window", "region", "fullscreen"}:
        raise ValueError(f"不支持的捕获模式：{mode}")

    return AppConfig(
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

        self.setWindowTitle("屏幕实时翻译 - 设置")
        self.setMinimumWidth(460)
        self._build_ui()
        self._load_config(config)

    @property
    def result_config(self) -> AppConfig | None:
        return self._result_config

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

        key_row = QHBoxLayout()
        self._api_key_edit = QLineEdit(self)
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_edit.setPlaceholderText("请输入 API Key（仅保存于本机）")
        self._toggle_key_btn = QPushButton("显示", self)
        self._toggle_key_btn.setFixedWidth(56)
        self._toggle_key_btn.setCheckable(True)
        self._toggle_key_btn.toggled.connect(self._on_toggle_key_visibility)
        key_row.addWidget(self._api_key_edit)
        key_row.addWidget(self._toggle_key_btn)
        form.addRow("API Key：", key_row)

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

        self._hotkey_edit = QLineEdit(self)
        self._hotkey_edit.setPlaceholderText("例如 Ctrl+Alt+T")
        form.addRow("全局热键：", self._hotkey_edit)

        self._capture_mode_combo = QComboBox(self)
        for value, label in CAPTURE_MODE_OPTIONS:
            self._capture_mode_combo.addItem(label, value)
        form.addRow("捕获模式：", self._capture_mode_combo)

        self._ocr_backend_combo = QComboBox(self)
        for value, label in OCR_BACKEND_OPTIONS:
            self._ocr_backend_combo.addItem(label, value)
        form.addRow("OCR 后端：", self._ocr_backend_combo)

        root.addLayout(form)

        tip = QLabel("提示：保存后新配置将立即生效，API Key 不会写入日志。", self)
        tip.setStyleSheet("color: #64748b; font-size: 12px;")
        root.addWidget(tip)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            parent=self,
        )
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save_btn is not None:
            save_btn.setText("保存")
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText("取消")
        buttons.accepted.connect(self._on_save_clicked)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    @staticmethod
    def _select_combo_data(combo: Any, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        else:
            combo.addItem(value, value)
            combo.setCurrentIndex(combo.count() - 1)

    def _load_config(self, cfg: AppConfig) -> None:
        self._provider_combo.blockSignals(True)
        self._select_combo_data(self._provider_combo, cfg.translator_provider)
        self._provider_combo.blockSignals(False)
        self._api_base_edit.setText(cfg.api_base)
        self._api_key_edit.setText(cfg.api_key)
        self._model_edit.setText(cfg.model)
        self._select_combo_data(self._source_lang_combo, cfg.source_lang)
        self._select_combo_data(self._target_lang_combo, cfg.target_lang)
        self._hotkey_edit.setText(cfg.hotkey)
        self._select_combo_data(self._capture_mode_combo, cfg.capture_mode)
        self._select_combo_data(self._ocr_backend_combo, cfg.ocr_backend)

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

    def _on_toggle_key_visibility(self, checked: bool) -> None:
        if checked:
            self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self._toggle_key_btn.setText("隐藏")
        else:
            self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._toggle_key_btn.setText("显示")

    def build_config(self) -> AppConfig:
        return validate_and_build_config(
            translator_provider=str(self._provider_combo.currentData() or "deepseek"),
            api_base=self._api_base_edit.text(),
            api_key=self._api_key_edit.text(),
            model=self._model_edit.text(),
            source_lang=str(self._source_lang_combo.currentData() or "auto"),
            target_lang=str(self._target_lang_combo.currentData() or "zh"),
            ocr_backend=str(self._ocr_backend_combo.currentData() or "windows"),
            hotkey=self._hotkey_edit.text(),
            capture_mode=str(self._capture_mode_combo.currentData() or "active_window"),
        )

    def _on_save_clicked(self) -> None:
        try:
            new_cfg = self.build_config()
        except ValueError as exc:
            QMessageBox.warning(self, "配置校验失败", str(exc))
            return

        if self._config_store is not None:
            try:
                self._config_store.save(new_cfg)
            except Exception as exc:
                QMessageBox.critical(self, "保存失败", f"无法写入配置文件：{exc}")
                return

        self._result_config = new_cfg
        if self._on_saved is not None:
            self._on_saved(new_cfg)
        if _PYSIDE6_AVAILABLE:
            self.config_saved.emit(new_cfg)
        self.accept()
