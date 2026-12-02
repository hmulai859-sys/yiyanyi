"""Mock OCR / 翻译 / 缓存 / 流水线 测试（离线，无需真实屏幕与 key）。"""

import time

from screentranslate.ocr.mock_ocr import MockOcrEngine
from screentranslate.translate.cache import TranslationCache
from screentranslate.translate.mock import MockTranslator
from screentranslate.pipeline import ScreenTranslatePipeline


def test_mock_ocr_returns_structured_result():
    eng = MockOcrEngine(lang="en")
    r = eng.recognize(b"")
    assert r.engine == "mock"
    assert len(r.lines) == 3
    for ln in r.lines:
        assert ln.lineId
        assert ln.text
        assert ln.bbox.w > 0 and ln.bbox.h > 0


def test_mock_translator_deterministic():
    t = MockTranslator(target="zh-CN")
    r = t.translate(["Hello world", "unknown phrase"])
    assert r.ok is True
    assert r.texts[0] == "你好 世界"  # 逐词替换
    assert r.texts[1] == "[译]unknown phrase"  # 前缀兜底


def test_cache_dedup_and_lru():
    c = TranslationCache(max_entries=2, ttl_s=0)  # ttl 0 => 永不过期
    assert c.get("hello") is None
    c.put("hello", "你好")
    assert c.get("hello") == "你好"
    # 命中两次，无重复请求（由调用方跳过）
    assert c.get("hello") == "你好"
    c.put("a", "1")
    c.put("b", "2")
    # 超出上限，最旧的 "hello" 被逐出
    assert c.get("hello") is None
    assert c.get("a") == "1" and c.get("b") == "2"


def test_cache_ttl_expiry():
    c = TranslationCache(max_entries=10, ttl_s=0.02)
    c.put("x", "y")
    assert c.get("x") == "y"
    time.sleep(0.03)
    assert c.get("x") is None


def test_pipeline_full_chain_and_cache_reuse():
    ocr = MockOcrEngine(lang="en")
    tr = MockTranslator(target="zh-CN")
    cache = TranslationCache()
    pipe = ScreenTranslatePipeline(ocr, tr, cache)

    r1 = pipe.run(b"", source="en", target="zh-CN")
    assert len(r1.lines) == 3
    assert r1.cache_hits == 0
    assert r1.cache_misses == 3
    for ln in r1.lines:
        assert ln.translated
        assert ln.bbox is not None

    # 第二次同样内容：全部命中缓存，0 次翻译请求
    r2 = pipe.run(b"", source="en", target="zh-CN")
    assert r2.cache_hits == 3
    assert r2.cache_misses == 0
    assert [ln.translated for ln in r2.lines] == [ln.translated for ln in r1.lines]


def test_pipeline_merges_paragraphs():
    ocr = MockOcrEngine(lang="en")
    pipe = ScreenTranslatePipeline(ocr, MockTranslator(), TranslationCache())
    r = pipe.run(b"", source="en", target="zh-CN")
    ids = [ln.paragraphId for ln in r.lines]
    # 样例：前两行一段，第三行另一段
    assert ids[0] == ids[1]
    assert ids[0] != ids[2]
