"""OCR 引擎抽象基类。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Union

from ..types import OcrResult

# image 可为：编码后的图像字节(PNG/JPEG)、文件路径、或 Pillow Image 对象。
ImageInput = Union[bytes, str, object]


class OcrEngine(ABC):
    """从图像识别文字与位置，输出 OcrResult（[{text, bbox, lineId}]）。"""

    name: str = "base"

    def __init__(self, lang: str = "en"):
        self.lang = lang

    @abstractmethod
    def recognize(self, image: ImageInput, lang: Optional[str] = None) -> OcrResult:
        """识别图像中的文字与坐标。

        参数 image：编码图像字节 / 文件路径 / PIL.Image。
        返回 OcrResult，其中 lines 的 bbox 相对图像左上角。
        """
        raise NotImplementedError
