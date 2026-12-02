"""Mock OCR 引擎：离线、无需真实屏幕，用于测试与无真实 OCR 依赖时跑通全链路。"""

from __future__ import annotations

import io
import time
from typing import List, Optional

from ..types import Bbox, OcrLine, OcrResult
from .base import ImageInput, OcrEngine


def _image_size(image: ImageInput) -> tuple:
    """尽力读取图像尺寸；失败则回退 1920x1080。"""
    try:
        from PIL import Image

        if isinstance(image, bytes):
            im = Image.open(io.BytesIO(image))
        elif isinstance(image, str):
            im = Image.open(image)
        else:
            im = image  # 假定已是 PIL.Image
        return im.size  # (width, height)
    except Exception:  # noqa: BLE001
        return (1920, 1080)


class MockOcrEngine(OcrEngine):
    """确定性 OCR：无输入时返回内置样例；也可通过 lines 注入固定结果。"""

    name = "mock"

    def __init__(self, lang: str = "en", lines: Optional[List[OcrLine]] = None):
        super().__init__(lang=lang)
        self._lines = lines

    def recognize(self, image: ImageInput, lang: Optional[str] = None) -> OcrResult:
        w, h = _image_size(image)
        used_lang = lang or self.lang
        if self._lines is not None:
            lines = self._lines
        else:
            lines = _sample_lines(w, h)
        return OcrResult(
            lines=[OcrLine(**{**ln.__dict__}) for ln in lines],  # 浅拷贝，避免外部改动
            width=w,
            height=h,
            engine=self.name,
            lang=used_lang,
            ts=time.time(),
        )


def _sample_lines(w: int, h: int) -> List[OcrLine]:
    """生成三段示例文本，模拟多行 + 两段。"""
    line_h = 40
    gap = 12
    start_y = h // 4

    def box(y: int, text: str) -> Bbox:
        return Bbox(x=int(w * 0.1), y=y, w=int(w * 0.5), h=line_h)

    lines = [
        OcrLine(lineId="L0", text="Hello world", bbox=box(start_y, "Hello world"), confidence=0.99),
        OcrLine(lineId="L1", text="This is a test", bbox=box(start_y + line_h + gap, "This is a test"), confidence=0.98),
        # 第二段：往下空一大段
        OcrLine(lineId="L2", text="Second paragraph", bbox=box(start_y + (line_h + gap) * 4, "Second paragraph"), confidence=0.97),
    ]
    return lines
