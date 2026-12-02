"""可选 PaddleOCR 适配，复用当前语言的模型。"""
from __future__ import annotations

from io import BytesIO

from src.models.types import CapturedImage, OcrBlock, OcrResult
from src.ocr.base import OcrEngine
from src.ocr.merge import merge_lines_to_paragraphs, screen_rect


class PaddleOcrEngine(OcrEngine):
    name = 'paddle'

    def __init__(self) -> None:
        self._model = None
        self._language = None

    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult:
        try:
            from paddleocr import PaddleOCR
            from PIL import Image
            import numpy as np
        except ImportError:
            raise RuntimeError('请先安装可选依赖 paddlepaddle、paddleocr、Pillow。') from None
        tag = next((t for t in languages if t and t != 'auto'), 'zh').lower().split('-')[0]
        lang = {'zh': 'ch', 'ja': 'japan', 'ko': 'korean', 'de': 'german', 'fr': 'fr'}.get(tag, tag)
        if self._language != lang:
            self._model = PaddleOCR(lang=lang)
            self._language = lang
        with Image.open(BytesIO(image.bitmap)) as pil:
            size = pil.size
            pixels = np.asarray(pil.convert('RGB'))[:, :, ::-1].copy()  # Paddle 接受 BGR
        if hasattr(self._model, 'predict'):  # 3.x
            rows = ((box, text) for page in self._model.predict(pixels)
                    for box, text in zip(page['rec_polys'], page['rec_texts'], strict=True))
        else:  # 2.x
            rows = ((box, rec[0]) for page in self._model.ocr(pixels, cls=False) or []
                    for box, rec in page or [])
        blocks = []
        for box, text in rows:
            xs, ys = zip(*box)
            rect = screen_rect((min(xs), min(ys), max(xs), max(ys)), size, image.rect)
            blocks.append(OcrBlock(str(text), rect))
        return OcrResult(merge_lines_to_paragraphs(blocks), lang, self.name)
