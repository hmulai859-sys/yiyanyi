"""配置加载测试：验证 key 绝不硬编码、env 覆盖、文件读取。"""

import json

from screentranslate.config import load_config


def test_default_no_key(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # 无 config.json
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    cfg = load_config()
    assert cfg.deepseek.api_key == ""  # 默认无 key
    assert cfg.deepseek.base_url == "https://api.deepseek.com"
    assert cfg.translate_engine == "deepseek"


def test_env_key_override(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env-123")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-reasoner")
    cfg = load_config()
    assert cfg.deepseek.api_key == "sk-env-123"
    assert cfg.deepseek.model == "deepseek-reasoner"


def test_file_load(monkeypatch, tmp_path):
    p = tmp_path / "config.json"
    p.write_text(
        json.dumps(
            {
                "target_lang": "zh-CN",
                "translate_engine": "mock",
                "deepseek": {"api_key": "sk-file-456", "model": "m1"},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    cfg = load_config()
    assert cfg.deepseek.api_key == "sk-file-456"
    assert cfg.deepseek.model == "m1"
    assert cfg.translate_engine == "mock"


def test_env_beats_file(monkeypatch, tmp_path):
    (tmp_path / "config.json").write_text(
        json.dumps({"deepseek": {"api_key": "sk-file"}}), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-env")
    cfg = load_config()
    assert cfg.deepseek.api_key == "sk-env"
