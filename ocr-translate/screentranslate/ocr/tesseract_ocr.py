"""Tesseract OCR 引擎（备选，离线）。

依赖：pip install pytesseract pillow，并安装 Tesseract-OCR 二进制
（Windows 安装包 / choco install tesseract / apt install tesseract-ocr）。
支持通过 config.tesseract_cmd 指定可执行文件路径。
"""

from __future__ import annotations

import io
import time
from typing import List, Optional

from ..types import Bbox, OcrLine, OcrResult, OcrWord
from .base import ImageInput, OcrEngine
from .merge import merge_words_to_lines

_TESSERACT_MSG = (
    "Tesseract 需要 pytesseract + pillow 依赖与 Tesseract 二进制："
    "pip install pytesseract pillow，然后安装 Tesseract-OCR。"
)


class TesseractOcrEngine(OcrEngine):
    name = "tesseract"

    def __init__(self, lang: str = "eng", tesseract_cmd: str = ""):
        super().__init__(lang=lang)
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(_TESSERACT_MSG) from e
        self._pytesseract = pytesseract
        self._Image = Image
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    def recognize(self, image: ImageInput, lang: Optional[str] = None) -> OcrResult:
        used_lang = lang or self.lang
        pil = self._to_pil(image)
        w, h = pil.size

        data = self._pytesseract.image_to_data(
            pil, lang=used_lang, output_type=self._pytesseract.Output.DICT
        )
        words: List[OcrWord] = []
        for i, text in enumerate(data["text"]):
            text = (text or "").strip()
            if not text:
                continue
            conf = data["conf"][i]
            if conf == "-1":
                conf_val = None
            else:
                try:
                    conf_val = float(conf) / 100.0
                except (TypeError, ValueError):
                    conf_val = None
            words.append(
                OcrWord(
                    text=text,
                    bbox=Bbox(
                        x=int(data["left"][i]),
                        y=int(data["top"][i]),
                        w=int(data["width"][i]),
                        h=int(data["height"][i]),
                    ),
                    confidence=conf_val,
                )
            )

        lines = merge_words_to_lines(words)
        return OcrResult(
            lines=lines,
            width=w,
            height=h,
            engine=self.name,
            lang=used_lang,
            ts=time.time(),
        )

    def _to_pil(self, image: ImageInput):
        if isinstance(image, bytes):
            return self._Image.open(io.BytesIO(image))
        if isinstance(image, str):
            return self._Image.open(image)
        return image  # 假定已是 PIL.Image
