"""Windows.Media.Ocr（离线）；优先使用当前的 PyWinRT，也兼容 winsdk。"""
from __future__ import annotations

import asyncio
from io import BytesIO
import sys

from src.models.types import CapturedImage, OcrBlock, OcrResult
from src.ocr.base import OcrEngine
from src.ocr.merge import merge_lines_to_paragraphs, merge_words_to_line, screen_rect


class WindowsOcrEngine(OcrEngine):
    name = 'windows'

    def recognize(self, image: CapturedImage, languages: list[str]) -> OcrResult:
        if sys.platform != 'win32':
            raise RuntimeError('Windows OCR 仅适用于 Windows。')
        try:
            try:
                from winrt.windows.globalization import Language
                from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
                from winrt.windows.media.ocr import OcrEngine as Engine
                from winrt.windows.storage.streams import DataWriter
            except ImportError:
                from winsdk.windows.globalization import Language
                from winsdk.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
                from winsdk.windows.media.ocr import OcrEngine as Engine
                from winsdk.windows.storage.streams import DataWriter
            from PIL import Image
        except ImportError:
            raise RuntimeError('Windows OCR 需要 PyWinRT 或 winsdk 和 Pillow；请安装运行依赖。') from None

        candidates = [lang for lang in languages if lang and lang != 'auto']
        engine = None
        for tag in candidates:
            engine = Engine.try_create_from_language(Language(tag))
            if engine is not None:
                break
        if not candidates:
            engine = Engine.try_create_from_user_profile_languages()
        if engine is None:
            raise RuntimeError('缺少所选语言的 OCR 组件，请在 Windows「时间和语言」中安装。')
        with Image.open(BytesIO(image.bitmap)) as source:
            pixels = source.convert('L')
        pixels.thumbnail((Engine.max_image_dimension, Engine.max_image_dimension))
        writer = DataWriter()
        writer.write_bytes(pixels.tobytes())
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), BitmapPixelFormat.GRAY8, *pixels.size)

        async def detect():
            return await engine.recognize_async(bitmap)

        try:
            result = asyncio.run(detect())
        finally:
            bitmap.close()
            writer.close()
        lines = []
        for line in result.lines:
            words = []
            for word in line.words:
                r = word.bounding_rect
                box = screen_rect((r.x, r.y, r.x+r.width, r.y+r.height), pixels.size, image.rect)
                words.append(OcrBlock(word.text, box))
            merged = merge_words_to_line(words, line.text)
            if merged:
                lines.append(merged)
        return OcrResult(merge_lines_to_paragraphs(lines), engine.recognizer_language.language_tag, self.name)
