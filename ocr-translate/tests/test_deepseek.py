"""DeepSeek 翻译器测试：全部通过替换 urllib 完成，不联网、不需要 key。"""

import json
import urllib.error

import pytest

from screentranslate.config import DeepSeekConfig
from screentranslate.translate.deepseek import DeepSeekTranslator


class FakeResp:
    def __init__(self, data: bytes):
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._data


class FakeFP:
    def __init__(self, data: bytes):
        self._data = data

    def read(self):
        return self._data

    def close(self):
        pass


def _make_ok_response(texts):
    body = {"choices": [{"message": {"content": json.dumps(texts, ensure_ascii=False)}}]}
    return FakeResp(json.dumps(body).encode("utf-8"))


def _mk(key="test-key", **kw):
    cfg = DeepSeekConfig(api_key=key, min_request_interval_s=0.0, retry_backoff_s=0.0)
    for k, v in kw.items():
        setattr(cfg, k, v)
    return DeepSeekTranslator(config=cfg, source="en", target="zh-CN")


def test_translate_batch_context_joined(monkeypatch):
    calls = {}

    def fake_urlopen(req, timeout=None):
        payload = json.loads(req.data.decode("utf-8"))
        calls["payload"] = payload
        return _make_ok_response(["你好 世界", "这是 测试"])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    tr = _mk()
    r = tr.translate(["Hello world", "This is a test"], source="en", target="zh-CN")
    assert r.ok is True
    assert r.texts == ["你好 世界", "这是 测试"]
    # 整屏一次发送（上下文拼接）
    prompt = calls["payload"]["messages"][1]["content"]
    assert "Hello world" in prompt and "This is a test" in prompt
    assert calls["payload"]["model"] == "deepseek-chat"


def test_translate_no_key_fallback(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("不应发起请求")

    monkeypatch.setattr("urllib.request.urlopen", boom)
    tr = _mk(key="")  # 空 key
    r = tr.translate(["hello"], source="en", target="zh-CN")
    assert r.ok is False
    assert r.texts == ["hello"]  # 降级保留原文


def test_translate_retries_on_429_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def fake_urlopen(req, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise urllib.error.HTTPError(
                req.full_url, 429, "rate limited", {"Retry-After": "0"}, FakeFP(b"")
            )
        return _make_ok_response(["你好"])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    tr = _mk(max_retries=3)
    r = tr.translate(["hello"], source="en", target="zh-CN")
    assert r.ok is True
    assert calls["n"] == 3  # 2 次 429 + 1 次成功


def test_translate_failure_falls_back_to_original(monkeypatch):
    def fake_urlopen(req, timeout=None):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    tr = _mk(max_retries=1)
    r = tr.translate(["hello", "world"], source="en", target="zh-CN")
    assert r.ok is False
    assert r.texts == ["hello", "world"]  # 失败降级保留原文


def test_translate_chunks_large_batch(monkeypatch):
    calls = {"n": 0}

    def fake_urlopen(req, timeout=None):
        calls["n"] += 1
        payload = json.loads(req.data.decode("utf-8"))
        n_lines = len(payload["messages"][1]["content"].splitlines()) - 1
        return _make_ok_response([f"t{i}" for i in range(n_lines)])

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    # 字符上限设小，强制分批
    tr = _mk(max_chars_per_request=20)
    texts = ["line one content", "line two content", "line three content"]
    r = tr.translate(texts, source="en", target="zh-CN")
    assert r.ok is True
    assert calls["n"] >= 2  # 确实分批
    # 结果仍与输入对齐
    assert len(r.texts) == len(texts)


def test_parse_response_tolerates_extra_text():
    tr = _mk()
    content = '好的，以下是译文：\n["你好", "世界"]\n（共2行）'
    assert tr._parse_response(content, 2) == ["你好", "世界"]
    assert tr._parse_response('["你好", "世界"]', 2) == ["你好", "世界"]
