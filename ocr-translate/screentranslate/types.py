"""核心数据类型与模块间契约。

坐标约定（重要，供截图/覆盖层两个兄弟模块对齐）：
- 所有 bbox 使用「左上角原点」像素坐标，相对**本次 OCR 输入图像**的左上角。
- 覆盖层要把译文画到屏幕上时：屏幕绝对坐标 = 截图区域原点(region_origin) + bbox。
- 即 OCR/翻译模块不关心屏幕绝对位置，只给出相对位置；偏移由截图模块提供、覆盖层负责换算。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Bbox:
    """矩形包围盒：{x, y, w, h}，x/y 为左上角，w/h 为宽高，单位像素。"""

    x: int
    y: int
    w: int
    h: int

    @property
    def x2(self) -> int:
        return self.x + self.w

    @property
    def y2(self) -> int:
        return self.y + self.h

    def to_dict(self) -> dict:
        return {"x": int(self.x), "y": int(self.y), "w": int(self.w), "h": int(self.h)}

    @classmethod
    def from_xyxy(cls, x1: int, y1: int, x2: int, y2: int) -> "Bbox":
        return cls(x=int(x1), y=int(y1), w=int(x2 - x1), h=int(y2 - y1))

    @classmethod
    def union(cls, boxes: List["Bbox"]) -> Optional["Bbox"]:
        if not boxes:
            return None
        x1 = min(b.x for b in boxes)
        y1 = min(b.y for b in boxes)
        x2 = max(b.x2 for b in boxes)
        y2 = max(b.y2 for b in boxes)
        return cls.from_xyxy(x1, y1, x2, y2)

    def height(self) -> int:
        return self.h

    def center_y(self) -> float:
        return self.y + self.h / 2.0

    def vertical_gap(self, other: "Bbox") -> int:
        """两框在垂直方向的最小间隔（同一行时可为负值）。"""
        if self.y2 <= other.y:
            return other.y - self.y2
        if other.y2 <= self.y:
            return self.y - other.y2
        return 0

    def horizontal_overlap_ratio(self, other: "Bbox") -> float:
        """水平重叠占比（相对较窄的一框）。"""
        overlap = min(self.x2, other.x2) - max(self.x, other.x)
        if overlap <= 0:
            return 0.0
        narrower = min(self.w, other.w)
        return overlap / narrower if narrower else 0.0


@dataclass
class OcrWord:
    text: str
    bbox: Bbox
    confidence: Optional[float] = None

    def to_dict(self) -> dict:
        d = {"text": self.text, "bbox": self.bbox.to_dict()}
        if self.confidence is not None:
            d["confidence"] = round(float(self.confidence), 4)
        return d


@dataclass
class OcrLine:
    """OCR 输出的一行文本。lineId 由 OCR 模块分配，覆盖层用它与译文对齐。"""

    lineId: str
    text: str
    bbox: Bbox
    paragraphId: Optional[str] = None
    confidence: Optional[float] = None
    words: Optional[List[OcrWord]] = None

    def to_dict(self) -> dict:
        d = {
            "lineId": self.lineId,
            "text": self.text,
            "bbox": self.bbox.to_dict(),
        }
        if self.paragraphId is not None:
            d["paragraphId"] = self.paragraphId
        if self.confidence is not None:
            d["confidence"] = round(float(self.confidence), 4)
        if self.words is not None:
            d["words"] = [w.to_dict() for w in self.words]
        return d


@dataclass
class OcrResult:
    """OCR 输出：结构化结果 [{text, bbox, lineId}]（含段落合并）。"""

    lines: List[OcrLine]
    width: int
    height: int
    engine: str = ""
    lang: str = ""
    ts: float = 0.0

    @property
    def texts(self) -> List[str]:
        return [ln.text for ln in self.lines]

    def to_dict(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "engine": self.engine,
            "lang": self.lang,
            "ts": self.ts,
            "lines": [ln.to_dict() for ln in self.lines],
        }


@dataclass
class TranslatedLine:
    """翻译结果的一行：原文 + 译文 + 位置，覆盖层据此绘制。"""

    lineId: str
    original: str
    translated: str
    bbox: Bbox
    paragraphId: Optional[str] = None
    cached: bool = False
    ok: bool = True

    def to_dict(self) -> dict:
        return {
            "lineId": self.lineId,
            "original": self.original,
            "translated": self.translated,
            "bbox": self.bbox.to_dict(),
            "paragraphId": self.paragraphId,
            "cached": self.cached,
            "ok": self.ok,
        }


@dataclass
class PipelineResult:
    """整屏一次处理（截图→OCR→翻译→缓存）的结果。"""

    lines: List[TranslatedLine]
    source: str
    target: str
    engine_ocr: str
    engine_translate: str
    cache_hits: int = 0
    cache_misses: int = 0
    latency_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "target": self.target,
            "engine_ocr": self.engine_ocr,
            "engine_translate": self.engine_translate,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "latency_ms": round(self.latency_ms, 2),
            "lines": [ln.to_dict() for ln in self.lines],
        }
