"""行/段落合并逻辑测试。"""

from screentranslate.ocr.merge import (
    merge_lines_to_paragraphs,
    merge_words_to_lines,
)
from screentranslate.types import Bbox, OcrLine, OcrWord


def _line(lineId, y, h=20, x=0, w=100):
    return OcrLine(lineId=lineId, text=lineId, bbox=Bbox(x, y, w, h))


def test_merge_words_to_lines_groups_by_vertical_proximity():
    words = [
        OcrWord("A", Bbox(0, 0, 10, 10)),
        OcrWord("B", Bbox(20, 1, 10, 10)),   # 与 A 同一行
        OcrWord("C", Bbox(0, 40, 10, 10)),   # 下一行
    ]
    lines = merge_words_to_lines(words)
    assert len(lines) == 2
    assert lines[0].text == "A B"
    assert lines[1].text == "C"
    assert lines[0].bbox.to_dict() == {"x": 0, "y": 0, "w": 30, "h": 11}


def test_merge_lines_to_paragraphs_keeps_close_lines_together():
    lines = [
        _line("L0", y=0),
        _line("L1", y=30),    # 距 L0 30px，行高20，gap_ratio1.6 => 阈值32，合并
        _line("L2", y=200),   # 大间隔 => 新段落
        _line("L3", y=230),   # 合并到 L2
    ]
    merged = merge_lines_to_paragraphs(lines, gap_ratio=1.6, horizontal_overlap=0.4)
    assert merged[0].paragraphId == merged[1].paragraphId == "P0"
    assert merged[2].paragraphId == merged[3].paragraphId == "P1"
    assert merged[0].paragraphId != merged[2].paragraphId


def test_merge_paragraphs_respects_horizontal_overlap():
    # 垂直相近但水平完全不重叠 => 不合并
    lines = [
        OcrLine("L0", "left", Bbox(0, 0, 100, 20)),
        OcrLine("L1", "right", Bbox(300, 30, 100, 20)),
    ]
    merged = merge_lines_to_paragraphs(lines, gap_ratio=1.6, horizontal_overlap=0.4)
    assert merged[0].paragraphId != merged[1].paragraphId
