"""本地像素框映射成屏幕矩形；只合并上下紧邻且对齐的文字行。"""
from __future__ import annotations

from collections.abc import Iterable
from math import ceil, floor

from src.models.types import OcrBlock, Rect


def screen_rect(bounds: tuple[float, float, float, float], size: tuple[int, int], target: Rect) -> Rect:
    """bounds 为 OCR 输入位图内的 (left, top, right, bottom)，非屏幕坐标。"""
    x1, y1, x2, y2 = bounds
    w, h = size
    left, top = max(0, floor(x1 * target.width / w)), max(0, floor(y1 * target.height / h))
    right = min(target.width, ceil(x2 * target.width / w))
    bottom = min(target.height, ceil(y2 * target.height / h))
    return Rect(target.x + left, target.y + top, max(0, right-left), max(0, bottom-top))


def merge_words_to_line(words: Iterable[OcrBlock], text: str | None = None) -> OcrBlock | None:
    words = [w for w in words if w.text.strip() and min(w.rect.width, w.rect.height) > 0]
    if not words:
        return None
    left, top = min(w.rect.x for w in words), min(w.rect.y for w in words)
    right = max(w.rect.x + w.rect.width for w in words)
    bottom = max(w.rect.y + w.rect.height for w in words)
    return OcrBlock(text or ' '.join(w.text for w in words), Rect(left, top, right-left, bottom-top))


def merge_lines_to_paragraphs(lines: Iterable[OcrBlock], gap_ratio: float = 0.55,
                              horizontal_overlap: float = 0.65) -> list[OcrBlock]:
    paragraphs: list[list[OcrBlock]] = []
    for line in sorted(lines, key=lambda b: (b.rect.y, b.rect.x)):
        r = line.rect
        if not line.text.strip() or min(r.width, r.height) <= 0:
            continue
        if paragraphs:
            p = paragraphs[-1][-1].rect
            gap = r.y - (p.y + p.height)
            overlap = min(r.x+r.width, p.x+p.width) - max(r.x, p.x)
            if (0 <= gap <= gap_ratio * min(p.height, r.height)
                    and overlap >= horizontal_overlap * min(r.width, p.width)
                    and abs(r.x-p.x) <= min(r.height, p.height)
                    and max(r.height, p.height) <= 1.5 * min(r.height, p.height)):
                paragraphs[-1].append(line)
                continue
        paragraphs.append([line])
    return [block for group in paragraphs if (block := merge_words_to_line(group, '\n'.join(b.text for b in group)))]
