from __future__ import annotations

import json
import os
from dataclasses import replace

import pytest

from src.config.schema import AppConfig
from src.config.settings import JsonConfigStore
from src.models.types import Hotkey


def test_atomic_config_roundtrip(tmp_path):
    path = tmp_path / 'new' / 'settings.json'
    store = JsonConfigStore(path)
    cfg = replace(store.load(), hotkey='Ctrl+F8', target_lang='ja', api_key='test-key-private')
    store.save(cfg)
    values = json.loads(path.read_text(encoding='utf8'))
    values['future_option'] = True
    path.write_text(json.dumps(values), encoding='utf8')
    assert JsonConfigStore(path).load() == cfg
    assert 'test-key-private' not in repr(cfg)
    if os.name == 'posix':
        assert (path.stat().st_mode & 0o077) == 0


@pytest.mark.parametrize('contents', ['[]', '{"api_key": 42}', 'not json'])
def test_config_corruption_not_overwritten(tmp_path, contents):
    path = tmp_path / 'settings.json'
    path.write_text(contents, encoding='utf8')
    with pytest.raises(ValueError, match='配置文件'):
        JsonConfigStore(path).load()
    assert path.read_text(encoding='utf8') == contents


def test_parse_hotkey_aliases():
    assert Hotkey.parse('CONTROL + Option + F9') == Hotkey(('alt', 'ctrl'), 'f9')


@pytest.mark.parametrize('bad', ['ALT+CTRL+', 'ctrl+alt', 'ctrl+Ctrl+A', 'XYZ+T', 'F25', 'Alt+太长'])
def test_bad_hotkey_rejected(bad):
    with pytest.raises(ValueError):
        Hotkey.parse(bad)
