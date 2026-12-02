"""行/段落合并（纯函数，便于独立测试）。

OCR 引擎给出「行级」框后，把相邻且语义相关的行合并成段落，
供翻译模块整段一次发（保持上下文、避免逐行断句）。
"""

from __future__ import annotations

from typing import List, Optional

from ..types import Bbox, OcrLine, OcrWord


def union_bbox(boxes: List[Bbox]) -> Optional[Bbox]:
    return Bbox.union(boxes)


def merge_words_to_lines(
    words: List[OcrWord],
    line_gap_ratio: float = 0.7,
    line_id_prefix: str = "L",
) -> List[OcrLine]:
    """把带框的词按垂直位置聚合成行（供 Tesseract 等只给词的引擎用）。

    算法：按中心 y 排序，垂直中心距 <= 行高 * line_gap_ratio 视为同一行。
    """
    if not words:
        return []

    ordered = sorted(words, key=lambda w: (w.bbox.center_y(), w.bbox.x))
    lines: List[List[OcrWord]] = []
    for w in ordered:
        if not lines:
            lines.append([w])
            continue
        last_line = lines[-1]
        line_h = max(x.bbox.h for x in last_line)
        if abs(w.bbox.center_y() - _line_center_y(last_line)) <= line_h * line_gap_ratio:
            last_line.append(w)
        else:
            lines.append([w])

    result: List[OcrLine] = []
    for i, group in enumerate(lines):
        group = sorted(group, key=lambda w: w.bbox.x)
        bbox = union_bbox([w.bbox for w in group])
        assert bbox is not None
        text = " ".join(w.text for w in group if w.text)
        conf = _avg([w.confidence for w in group if w.confidence is not None])
        result.append(
            OcrLine(
                lineId=f"{line_id_prefix}{i}",
                text=text,
                bbox=bbox,
                confidence=conf,
                words=group,
            )
        )
    return result


def _line_center_y(words: List[OcrWord]) -> float:
    return sum(w.bbox.center_y() for w in words) / len(words)


def merge_lines_to_paragraphs(
    lines: List[OcrLine],
    gap_ratio: float = 1.6,
    horizontal_overlap: float = 0.4,
    paragraph_id_prefix: str = "P",
) -> List[OcrLine]:
    """把行合并成段落（原地改 paragraphId 并返回新列表）。

    规则：相邻两行若
      - 垂直间隔 <= 行高中位数 * gap_ratio（足够近），且
      - 水平重叠占比 >= horizontal_overlap（大概率是同一段文字），
    则并入同一段落。
    """
    if not lines:
        return []

    med_h = _median([ln.bbox.h for ln in lines]) or 1.0
    result: List[OcrLine] = []
    para_idx = 0
    prev: Optional[OcrLine] = None

    for ln in lines:
        if prev is None:
            para_idx = 0
        else:
            gap = prev.bbox.vertical_gap(ln.bbox)
            overlap = prev.bbox.horizontal_overlap_ratio(ln.bbox)
            near = gap <= med_h * gap_ratio
            overlapped = overlap >= horizontal_overlap
            if not (near and overlapped):
                para_idx += 1

        ln.paragraphId = f"{paragraph_id_prefix}{para_idx}"
        result.append(ln)
        prev = ln

    return result


def _median(values: List[int]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _avg(values: List[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)
