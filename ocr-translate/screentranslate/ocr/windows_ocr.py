"""Windows 系统自带 OCR（Windows.Media.Ocr）引擎，离线可用。

依赖：pip install winsdk
运行环境：Windows 10/11（内置 OCR 引擎，无需联网、无需额外语言包，
系统「语言与区域」里添加过的 OCR 语言即可用）。
实现要点：图像字节 → SoftwareBitmap → OcrEngine.recognize_async。
"""

from __future__ import annotations

import asyncio
import io
import time
from typing import List, Optional

from ..types import Bbox, OcrLine, OcrResult, OcrWord
from .base import ImageInput, OcrEngine

_WINSDK_MSG = (
    "Windows OCR 需要 winsdk 依赖：pip install winsdk。"
    "仅在 Windows 10/11 上可用。"
)


class WindowsOcrEngine(OcrEngine):
    name = "windows"

    def __init__(self, lang: str = "en"):
        super().__init__(lang=lang)
        self._winsdk = self._import_winsdk()

    @staticmethod
    def _import_winsdk():
        try:
            import winsdk  # type: ignore
            return winsdk
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(_WINSDK_MSG) from e

    def recognize(self, image: ImageInput, lang: Optional[str] = None) -> OcrResult:
        winsdk = self._winsdk
        from winsdk.windows.globalization import Language  # type: ignore
        from winsdk.windows.media.ocr import OcrEngine  # type: ignore

        used_lang = lang or self.lang
        bitmap = _decode_software_bitmap(winsdk, image)
        engine = _create_engine(OcrEngine, Language, used_lang)
        result = asyncio.run(engine.recognize_async(bitmap))

        lines: List[OcrLine] = []
        for i, line in enumerate(result.lines):
            words: List[OcrWord] = []
            wboxes: List[Bbox] = []
            for w in line.words:
                r = w.bounding_rect
                b = Bbox.from_xyxy(r.x, r.y, r.x + r.width, r.y + r.height)
                wboxes.append(b)
                words.append(OcrWord(text=w.text, bbox=b, confidence=None))
            bbox = Bbox.union(wboxes) if wboxes else Bbox(0, 0, 0, 0)
            lines.append(
                OcrLine(
                    lineId=f"L{i}",
                    text=line.text,
                    bbox=bbox,
                    confidence=None,
                    words=words,
                )
            )

        return OcrResult(
            lines=lines,
            width=bitmap.pixel_width,
            height=bitmap.pixel_height,
            engine=self.name,
            lang=used_lang,
            ts=time.time(),
        )


def _create_engine(OcrEngine, Language, lang: str):
    """优先按指定语言创建，失败回退到系统用户语言。"""
    try:
        return OcrEngine.try_create_from_language(Language(lang))
    except Exception:  # noqa: BLE001
        pass
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError(
            "无法创建 Windows OCR 引擎。请在 Windows「语言与区域」中确认"
            "已安装对应语言的 OCR 组件。"
        )
    return engine


def _decode_software_bitmap(winsdk, image: ImageInput):
    """把图像字节/路径/PIL.Image 解码为 SoftwareBitmap。"""
    from winsdk.windows.graphics.imaging import BitmapDecoder  # type: ignore
    from winsdk.windows.storage.streams import (  # type: ignore
        DataWriter,
        InMemoryRandomAccessStream,
    )

    data = _to_png_bytes(image)
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream.get_output_stream_at(0))
    writer.write_bytes(data)
    writer.store_async()
    writer.flush_async()
    stream.seek(0)

    decoder = _sync(BitmapDecoder.create_async(stream))
    bitmap = _sync(decoder.get_software_bitmap_async())
    return bitmap


def _to_png_bytes(image: ImageInput) -> bytes:
    if isinstance(image, bytes):
        # 假设已是 PNG/JPEG 编码；Windows 解码器两者都支持。
        return image
    if isinstance(image, str):
        with open(image, "rb") as f:
            return f.read()
    # 假定 PIL.Image
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _sync(op):
    """Windows Runtime 的异步操作转同步（winsdk 内 await 依赖 loop）。"""
    import asyncio

    async def _await():
        return await op

    return asyncio.run(_await())
