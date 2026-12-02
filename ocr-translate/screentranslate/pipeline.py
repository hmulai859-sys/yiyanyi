"""流水线：截图 → OCR → 翻译（带缓存）→ 覆盖层数据。

单次 run：对一张图做 OCR，逐行查翻译缓存，未命中的行批量交给翻译器，
合并回带 bbox 的结果，供覆盖层绘制。
"""

from __future__ import annotations

import time
from typing import List, Optional

from .config import Config
from .ocr import OcrEngine, merge_lines_to_paragraphs
from .translate import TranslationCache, Translator
from .types import OcrResult, PipelineResult, TranslatedLine


class ScreenTranslatePipeline:
    def __init__(
        self,
        ocr: OcrEngine,
        translator: Translator,
        cache: Optional[TranslationCache] = None,
        merge_paragraphs: bool = True,
    ):
        self.ocr = ocr
        self.translator = translator
        self.cache = cache or TranslationCache()
        self.merge_paragraphs = merge_paragraphs

    def run(
        self,
        image,
        source: str = "auto",
        target: str = "zh-CN",
        ocr_lang: Optional[str] = None,
    ) -> PipelineResult:
        start = time.monotonic()

        ocr_result: OcrResult = self.ocr.recognize(image, lang=ocr_lang)
        lines = ocr_result.lines
        if self.merge_paragraphs:
            lines = merge_lines_to_paragraphs(lines)

        # 逐行查缓存
        texts = [ln.text for ln in lines]
        hits = 0
        misses_idx: List[int] = []
        resolved: List[str] = [""] * len(texts)
        cached_flags: List[bool] = [False] * len(texts)

        for i, t in enumerate(texts):
            hit = self.cache.get(t, source, target)
            if hit is not None:
                resolved[i] = hit
                cached_flags[i] = True
                hits += 1
            else:
                misses_idx.append(i)

        if misses_idx:
            miss_texts = [texts[i] for i in misses_idx]
            tr = self.translator.translate(miss_texts, source=source, target=target)
            for k, i in enumerate(misses_idx):
                translated = tr.texts[k] if k < len(tr.texts) else texts[i]
                resolved[i] = translated
                if tr.ok:
                    self.cache.put(texts[i], translated, source, target)

        out_lines = [
            TranslatedLine(
                lineId=ln.lineId,
                original=ln.text,
                translated=resolved[i],
                bbox=ln.bbox,
                paragraphId=ln.paragraphId,
                cached=cached_flags[i],
                ok=True,
            )
            for i, ln in enumerate(lines)
        ]

        return PipelineResult(
            lines=out_lines,
            source=source,
            target=target,
            engine_ocr=ocr_result.engine,
            engine_translate=self.translator.name,
            cache_hits=hits,
            cache_misses=len(misses_idx),
            latency_ms=(time.monotonic() - start) * 1000.0,
        )
