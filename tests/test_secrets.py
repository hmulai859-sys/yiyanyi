import json
import traceback
from dataclasses import replace

import pytest

from src.config import secrets
from src.config.schema import AppConfig
from src.config.settings import JsonConfigStore


KEY = 'synthetic-private-test-value'


def test_keyring_crud_uses_service_and_provider(fake_keyring_backend):
    backend = secrets.create_secret_store()
    assert isinstance(backend, secrets.KeyringSecretStore)
    assert backend.get('deepseek') is None
    backend.set('deepseek', KEY)
    backend.set('other', 'another-value')
    assert fake_keyring_backend.values['ScreenTranslator', 'deepseek'] == KEY
    assert backend.get('other') == 'another-value'
    backend.delete('other')
    backend.delete('other')
    assert backend.get('other') is None and backend.get('deepseek') == KEY
    with pytest.raises(secrets.SecretStoreError):
        backend.get('')


@pytest.mark.parametrize('failure', ['import', 'priority', 'probe'])
def test_factory_refuses_writes_when_backend_unavailable(monkeypatch, fake_keyring_backend, failure):
    def unavailable(*args):
        raise RuntimeError(KEY)

    if failure == 'import':
        monkeypatch.setattr(secrets, '_native_backend', unavailable)
    elif failure == 'priority':
        fake_keyring_backend.priority = 0
    else:
        monkeypatch.setattr(fake_keyring_backend, 'get_password', unavailable)
    store = secrets.create_secret_store()
    assert isinstance(store, secrets.NullSecretStore)
    with pytest.raises(secrets.SecretStoreError, match='无法安全保存'):
        store.set('deepseek', KEY)
    assert not fake_keyring_backend.values


def test_config_save_and_load_by_provider(tmp_path):
    path = tmp_path / 'config.json'
    store = JsonConfigStore(path)
    cfg = AppConfig(api_key=KEY)
    assert 'api_key' not in cfg.to_dict()
    assert not AppConfig.from_dict({'api_key': KEY}).api_key
    store.save(cfg)
    text = path.read_text(encoding='utf8')
    assert KEY not in text and 'api_key' not in json.loads(text)
    assert JsonConfigStore(path).load() == cfg
    store.save(replace(cfg, translator_provider='other', api_key='different-value'))
    assert store.read_api_key('deepseek') == KEY
    assert store.load().api_key == 'different-value'
    store.save(replace(cfg, api_key=''))
    assert store.read_api_key('deepseek') is None
    assert store.read_api_key('other') == 'different-value'


def test_migration_is_one_time_and_preserves_other_fields(tmp_path):
    path = tmp_path / 'config.json'
    data = {'translator_provider': 'custom', 'target_lang': 'ja', 'future': [1]}
    path.write_text(json.dumps({**data, 'api_key': KEY}), encoding='utf8')
    store = JsonConfigStore(path)
    assert store.load().api_key == KEY and store.warning is None
    assert json.loads(path.read_text(encoding='utf8')) == data
    assert store.read_api_key('custom') == KEY
    assert JsonConfigStore(path).load().api_key == KEY
    # 后续加载不能让旧值复活：模拟用户在系统凭据库中删除它。
    secrets.create_secret_store().delete('custom')
    assert store.load().api_key == ''


@pytest.mark.parametrize('failure', ['offline', 'refused', 'unverified'])
def test_failed_migration_keeps_original_and_reports_without_secrets(tmp_path, monkeypatch,
                                                                   fake_keyring_backend, caplog, failure):
    path = tmp_path / 'config.json'
    raw = json.dumps({'api_key': KEY, 'translator_provider': 'old'}, indent=2).encode()
    path.write_bytes(raw)
    if failure == 'offline':
        fake_keyring_backend.priority = 0
    elif failure == 'refused':
        def refused(service, provider, key):
            raise OSError(key)
        monkeypatch.setattr(fake_keyring_backend, 'set_password', refused)
    else:
        monkeypatch.setattr(fake_keyring_backend, 'set_password', lambda *args: None)
    store = JsonConfigStore(path)
    cfg = store.load()
    assert cfg.api_key == KEY and path.read_bytes() == raw
    assert '旧配置中的明文未删除' in store.warning
    assert KEY not in store.warning and KEY not in repr(cfg)
    with pytest.raises(secrets.SecretStoreError) as exc:
        store.save(replace(cfg, translator_provider='new', api_key='replacement'))
    assert path.read_bytes() == raw
    assert KEY not in ''.join(traceback.format_exception(exc.value)) and KEY not in caplog.text


def test_migration_retries_atomic_cleanup_after_io_error(tmp_path, monkeypatch):
    path = tmp_path / 'config.json'
    raw = json.dumps({'api_key': KEY}).encode()
    path.write_bytes(raw)
    store = JsonConfigStore(path)
    with monkeypatch.context() as m:
        def denied(*args):
            raise PermissionError()
        m.setattr('src.config.settings.os.replace', denied)
        assert store.load().api_key == KEY and '文件权限' in store.warning
        assert store.read_api_key('deepseek') == KEY and path.read_bytes() == raw
        assert not list(tmp_path.glob('.config-*.tmp'))
    assert store.load().api_key == KEY and store.warning is None
    assert 'api_key' not in json.loads(path.read_text(encoding='utf8'))


def test_failed_config_save_restores_deleted_key(tmp_path, monkeypatch):
    path = tmp_path / 'config.json'
    store = JsonConfigStore(path)
    cfg = AppConfig(api_key=KEY)
    store.save(cfg)
    raw = path.read_bytes()

    def denied(*args):
        raise PermissionError()

    monkeypatch.setattr('src.config.settings.os.replace', denied)
    with pytest.raises(PermissionError):
        store.save(replace(cfg, api_key=''))
    assert store.load() == cfg and path.read_bytes() == raw


def test_unavailable_without_legacy_never_creates_plaintext(tmp_path):
    path = tmp_path / 'config.json'
    store = JsonConfigStore(path, secret_store=secrets.NullSecretStore())
    cfg = store.load()
    assert cfg.api_key == '' and '系统凭据库不可用' in store.warning
    with pytest.raises(secrets.SecretStoreError, match='无法安全保存'):
        store.save(replace(cfg, api_key=KEY))
    assert not path.exists()
