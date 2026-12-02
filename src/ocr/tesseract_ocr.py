"""Tesseract 离线识别：先按 TSV 的块、段、行编号分组，避免左右栏串行。"""
from __future__ import annotations

from collections import defaultdict
from io import BytesIO

from src.models.types import CapturedImage, OcrBlock, OcrResult
from src.ocr.base import OcrEngine
from src.ocr.merge import merge_lines_to_paragraphs, merge_words_to_line, screen_rect

_CODES = {'en': 'eng', 'zh': 'chi_sim', 'zh-tw': 'chi_tra', 'zh-hant': 'chi_tra',
          'ja': 'jpn', 'ko': 'kor', 'fr': 'fra', 'de': 'deu', 'es': 'spa', 'ru': 'rus',
          'pt': 'por', 'it': 'ita', 'ar': 'ara', 'nl': 'nld'}


def tesseract_language(languages: list[str]) -> str:
    tags = [tag.strip().lower().replace('_', '-') for tag in languages if tag and tag != 'auto']
    # Tesseract 不自动推断语言；未指定时使用可普遍获得的 eng 数据包。
    return '+'.join(dict.fromkeys(_CODES.get(t, _CODES.get(t.split('-')[0], t)) for t in tags)) or 'eng'


class TesseractOcrEngine(OcrEngine):
    name = 'tesseract'

    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult:
        try:
            import pytesseract as t
            from PIL import Image
        except ImportError:
            raise RuntimeError('请安装 pytesseract、Pillow 和系统的 Tesseract OCR。') from None
        lang = tesseract_language(languages)
        with Image.open(BytesIO(image.bitmap)) as pil:
            size = pil.size
            try:
                data = t.image_to_data(pil, lang=lang, output_type=t.Output.DICT, timeout=30)
            except (t.TesseractNotFoundError, t.TesseractError, RuntimeError):
                raise RuntimeError('Tesseract 识别失败，请检查可执行文件及所选语言数据包。') from None
        groups = defaultdict(list)
        for i, text in enumerate(data['text']):
            if not text or not text.strip():
                continue
            x, y, w, h = (int(data[k][i]) for k in ('left', 'top', 'width', 'height'))
            ident = tuple(data[k][i] for k in ('page_num', 'block_num', 'par_num', 'line_num'))
            groups[ident].append(OcrBlock(text.strip(), screen_rect((x, y, x+w, y+h), size, image.rect)))
        lines = [line for words in groups.values() if (line := merge_words_to_line(words))]
        return OcrResult(merge_lines_to_paragraphs(lines), lang, self.name)
