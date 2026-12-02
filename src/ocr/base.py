"""OCR 引擎接口。"""
from __future__ import annotations

from typing import Protocol

from src.models.types import CapturedImage, OcrResult


class OcrEngine(Protocol):
    """OCR 引擎。返回文本块 + 屏幕坐标。"""
    name: str

    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult:
        """识别图像中的文字，返回带屏幕坐标的文本块。languages 用 BCP-47 或 'zh'/'en' 等简码。"""
        ...
