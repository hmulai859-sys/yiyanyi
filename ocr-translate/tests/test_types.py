"""Bbox / 类型 基础测试。"""

from screentranslate.types import Bbox, OcrLine, OcrResult


def test_bbox_union_and_props():
    a = Bbox(0, 0, 10, 20)
    b = Bbox(5, 10, 20, 30)
    u = Bbox.union([a, b])
    assert u.to_dict() == {"x": 0, "y": 0, "w": 25, "h": 40}
    assert a.x2 == 10 and a.y2 == 20


def test_bbox_vertical_gap_and_overlap():
    a = Bbox(0, 0, 100, 20)
    b = Bbox(0, 30, 100, 20)
    assert a.vertical_gap(b) == 10
    assert a.horizontal_overlap_ratio(b) == 1.0

    c = Bbox(200, 0, 100, 20)
    assert a.horizontal_overlap_ratio(c) == 0.0


def test_ocr_result_to_dict_shape():
    ln = OcrLine(lineId="L0", text="hi", bbox=Bbox(0, 0, 5, 5), confidence=0.9)
    r = OcrResult(lines=[ln], width=100, height=50, engine="mock", lang="en")
    d = r.to_dict()
    assert d["lines"][0]["lineId"] == "L0"
    assert d["lines"][0]["bbox"] == {"x": 0, "y": 0, "w": 5, "h": 5}
    assert r.texts == ["hi"]
