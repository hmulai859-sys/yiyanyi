"""屏幕翻译：OCR → 翻译 模块（截图 → OCR → 翻译 → 覆盖层 的中间两段）。

对外暴露：
- types: OcrResult / OcrLine / Bbox / PipelineResult / TranslatedLine
- ocr: OcrEngine / WindowsOcrEngine / TesseractOcrEngine / MockOcrEngine / 合并函数
- translate: Translator / DeepSeekTranslator / MockTranslator / TranslationCache
- pipeline: ScreenTranslatePipeline
- config: Config / load_config
"""

from .types import (
    Bbox,
    OcrWord,
    OcrLine,
    OcrResult,
    TranslatedLine,
    PipelineResult,
)

__all__ = [
    "Bbox",
    "OcrWord",
    "OcrLine",
    "OcrResult",
    "TranslatedLine",
    "PipelineResult",
]

__version__ = "0.1.0"
