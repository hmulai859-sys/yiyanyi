"""OCR 引擎集合。"""

from .base import OcrEngine
from .merge import (
    merge_lines_to_paragraphs,
    merge_words_to_lines,
    union_bbox,
)
from .mock_ocr import MockOcrEngine

__all__ = [
    "OcrEngine",
    "MockOcrEngine",
    "merge_lines_to_paragraphs",
    "merge_words_to_lines",
    "union_bbox",
]

# 可选引擎懒加载，避免在没有 winsdk / pytesseract 的环境 import 失败。
try:  # pragma: no cover - 依赖可选
    from .windows_ocr import WindowsOcrEngine

    __all__.append("WindowsOcrEngine")
except Exception:  # noqa: BLE001 - 缺失依赖时跳过
    WindowsOcrEngine = None  # type: ignore

try:  # pragma: no cover - 依赖可选
    from .tesseract_ocr import TesseractOcrEngine

    __all__.append("TesseractOcrEngine")
except Exception:  # noqa: BLE001 - 缺失依赖时跳过
    TesseractOcrEngine = None  # type: ignore


def create_ocr_engine(name: str, lang: str = "en", **kwargs) -> OcrEngine:
    """按名称创建 OCR 引擎。name: windows | tesseract | mock。"""
    n = (name or "mock").lower()
    if n == "mock":
        return MockOcrEngine(lang=lang, **kwargs)
    if n == "windows":
        if WindowsOcrEngine is None:
            raise RuntimeError(
                "Windows OCR 不可用：请安装 winsdk（pip install winsdk），"
                "且需在 Windows 10/11 上运行。"
            )
        return WindowsOcrEngine(lang=lang, **kwargs)
    if n == "tesseract":
        if TesseractOcrEngine is None:
            raise RuntimeError(
                "Tesseract OCR 不可用：请安装 pytesseract 与 Tesseract 二进制"
                "（pip install pytesseract，并安装 Tesseract-OCR）。"
            )
        return TesseractOcrEngine(lang=lang, **kwargs)
    raise ValueError(f"未知 OCR 引擎：{name!r}（可选 windows/tesseract/mock）")
