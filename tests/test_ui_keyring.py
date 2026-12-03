"""Exercise the settings dialog offscreen using conftest's in-memory keyring."""
import os
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from main import collect_startup_notices
from src.config.schema import AppConfig
from src.config.secrets import NullSecretStore, SecretStoreError
from src.config.settings import JsonConfigStore
from src.ui.settings_dialog import (
    KEY_STATUS_SAVED,
    KEY_STATUS_UNAVAILABLE,
    KEY_STATUS_UNSET,
    SettingsDialog,
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["test-ui", "-platform", "offscreen"])


@pytest.fixture
def store(tmp_path):
    return JsonConfigStore(tmp_path / "config.json")


def test_unset_key_disables_clear(app, store):
    cfg = store.load()
    assert store.read_api_key(cfg.translator_provider) is None
    dialog = SettingsDialog(cfg, store)
    assert dialog.api_key_status == KEY_STATUS_UNSET
    assert not dialog._clear_key_btn.isEnabled()


def test_saved_key_is_not_prefilled_and_untouched_field_keeps_it(app, store):
    store.save(AppConfig(api_key="saved-test-key"))
    cfg = store.load()
    assert cfg.api_key == "saved-test-key"
    dialog = SettingsDialog(cfg, store)
    assert dialog.api_key_status == KEY_STATUS_SAVED
    assert dialog._api_key_edit.text() == ""

    dialog._save_btn.click()
    assert dialog.result_config is not None
    assert store.read_api_key(cfg.translator_provider) == "saved-test-key"


def test_unavailable_store_offers_session_entry_not_persistent_save(app, tmp_path):
    store = JsonConfigStore(tmp_path / "config.json", secret_store=NullSecretStore())
    dialog = SettingsDialog(store.load(), store)
    assert dialog.api_key_status == KEY_STATUS_UNAVAILABLE
    assert "凭据库不可用" in dialog._key_status_label.text()
    assert dialog._api_key_edit.isEnabled()
    assert dialog._save_btn.text() == "仅本次使用"
    assert not dialog._save_btn.isEnabled()


def test_empty_session_key_cannot_be_applied(app, tmp_path):
    locked = JsonConfigStore(tmp_path / "config.json", secret_store=NullSecretStore())
    dialog = SettingsDialog(locked.load(), locked)
    QTest.keyClicks(dialog._api_key_edit, "   ")
    assert not dialog._save_btn.isEnabled()
    QTest.keyClicks(dialog._api_key_edit, "x")
    assert dialog._save_btn.isEnabled()
    QTest.keyClick(dialog._api_key_edit, Qt.Key.Key_Backspace)
    assert not dialog._save_btn.isEnabled()
    dialog._save_btn.click()
    assert dialog.result_config is None


def test_session_key_applies_without_persisting(app, store, monkeypatch):
    store.save(AppConfig())
    original_json = store.path.read_bytes()
    locked = JsonConfigStore(store.path, secret_store=NullSecretStore())
    save = Mock()
    monkeypatch.setattr(locked, "save", save)
    applied = []
    dialog = SettingsDialog(locked.load(), locked, on_saved=applied.append)
    QTest.keyClicks(dialog._api_key_edit, "session-test-key")
    assert dialog._save_btn.isEnabled()
    assert "仅本次" in dialog._key_status_label.text()
    dialog._save_btn.click()

    assert dialog.result_config is not None
    assert dialog.result_config.api_key == "session-test-key"
    assert applied == [dialog.result_config]
    assert "已保存" not in dialog._key_status_label.text()
    save.assert_not_called()
    assert store.path.read_bytes() == original_json
    # The locked view raises; use the same store after unlocking to check the key.
    assert store.read_api_key(dialog.result_config.translator_provider) is None
    assert store.load().api_key == ""


def test_changing_provider_drops_pending_session_key(app, store, monkeypatch):
    read = store.read_api_key

    def read_key(provider):
        if provider == "deepseek":
            raise SecretStoreError("凭据库不可用")
        return read(provider)

    monkeypatch.setattr(store, "read_api_key", read_key)
    dialog = SettingsDialog(AppConfig(), store)
    QTest.keyClicks(dialog._api_key_edit, "deepseek-session-key")
    dialog._provider_combo.setCurrentIndex(dialog._provider_combo.findData("openai"))
    assert dialog._api_key_edit.text() == ""
    assert dialog.api_key_status == KEY_STATUS_UNSET
    assert dialog._save_btn.text() == "保存"
    dialog._save_btn.click()
    assert read("openai") is None


def test_failed_save_preserves_input_and_reports_failure(app, store, monkeypatch):
    dialog = SettingsDialog(store.load(), store)
    monkeypatch.setattr(store, "save", Mock(side_effect=SecretStoreError("凭据库已锁定")))
    # Record the error instead of blocking the test on a modal acknowledgement.
    critical = Mock()
    monkeypatch.setattr(QMessageBox, "critical", critical)
    QTest.keyClicks(dialog._api_key_edit, "pending-test-key")
    dialog._save_btn.click()

    assert dialog._api_key_edit.text() == "pending-test-key"
    status = dialog._key_status_label.text()
    assert "保存失败" in status and "已保存" not in status
    assert critical.call_count == 1 and "保存失败" in critical.call_args.args[1]
    assert dialog.result_config is None

    assert dialog._save_btn.text() == "仅本次使用"
    dialog._save_btn.click()
    assert dialog.result_config.api_key == "pending-test-key"
    store.save.assert_called_once()


@pytest.mark.parametrize("action", ["clear_button", "erase_input"])
def test_explicit_clear_deletes_only_on_save(app, store, action):
    cfg = AppConfig(api_key="saved-test-key")
    store.save(cfg)
    dialog = SettingsDialog(store.load(), store)
    if action == "clear_button":
        dialog._clear_key_btn.click()
    else:
        QTest.keyClicks(dialog._api_key_edit, "x")
        QTest.keyClick(dialog._api_key_edit, Qt.Key.Key_Backspace)
    assert store.read_api_key(cfg.translator_provider) == cfg.api_key

    dialog._save_btn.click()
    assert dialog.result_config is not None and dialog.result_config.api_key == ""
    assert store.read_api_key(cfg.translator_provider) is None


def test_startup_notices_distinguish_unset_saved_and_unavailable(store):
    notices = collect_startup_notices(store, store.load())
    assert any("填写 API Key" in msg and not error for _, msg, error in notices)

    store.save(AppConfig(api_key="saved-test-key"))
    assert collect_startup_notices(store, store.load()) == []

    locked = JsonConfigStore(store.path, secret_store=NullSecretStore())
    notices = collect_startup_notices(locked, locked.load())
    assert any(title == "系统凭据库不可用" and error for title, _, error in notices)
    assert not any("填写 API Key" in msg for _, msg, _ in notices)
