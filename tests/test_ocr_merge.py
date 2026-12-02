from io import BytesIO
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

from src.models.types import CapturedImage, OcrBlock, Rect
from src.ocr.merge import merge_lines_to_paragraphs, merge_words_to_line, screen_rect
from src.ocr.tesseract_ocr import TesseractOcrEngine, tesseract_language


def test_words_preserve_recognizer_reading_order_and_union():
    words = [OcrBlock('一', Rect(-2, 3, 6, 8)), OcrBlock('二', Rect(6, 2, 4, 9))]
    assert merge_words_to_line(words, '一二') == OcrBlock('一二', Rect(-2, 2, 12, 9))
    assert merge_words_to_line([]) is None


def test_adjacent_lines_merge_but_separate_columns_and_paragraphs_do_not():
    lines = [OcrBlock('A', Rect(2, 4, 30, 10)), OcrBlock('B', Rect(3, 16, 20, 10)),
             OcrBlock('C', Rect(85, 18, 20, 10)), OcrBlock('D', Rect(2, 98, 80, 9))]
    assert merge_lines_to_paragraphs(reversed(lines)) == [
        OcrBlock('A\nB', Rect(2, 4, 30, 22)), lines[2], lines[3]]


def test_map_scaled_local_bitmap_to_negative_screen_origin():
    assert screen_rect((20, 12, 51, 29), (200, 100), Rect(-100, 5, 100, 50)) == Rect(-90, 11, 16, 9)


def test_tesseract_maps_language_and_preserves_columns(monkeypatch):
    assert tesseract_language(['zh-TW', 'en-US']) == 'chi_tra+eng'
    assert tesseract_language(['auto']) == 'eng'
    def image_to_data(image, lang, output_type, timeout):
        assert lang == 'jpn'
        return dict(text=['a', 'b'], left=[1, 60], top=[4, 4], width=[4, 5], height=[10, 10],
                    page_num=[1, 1], block_num=[1, 2], par_num=[1, 1], line_num=[1, 1])
    fake = SimpleNamespace(image_to_data=image_to_data, Output=SimpleNamespace(DICT='dict'))
    monkeypatch.setitem(sys.modules, 'pytesseract', fake)
    buf = BytesIO()
    Image.new('RGB', (100, 30)).save(buf, 'PNG')
    img = CapturedImage(buf.getvalue(), 100, 30, Rect(-400, 70, 100, 30))
    result = TesseractOcrEngine().recognize(img, ['ja'])
    assert result.blocks == [OcrBlock('a', Rect(-399, 74, 4, 10)), OcrBlock('b', Rect(-340, 74, 5, 10))]


@pytest.mark.parametrize('version', [2, 3])
def test_paddle_uses_recognized_polygons_and_screen_origin(monkeypatch, version):
    pytest.importorskip('numpy')  # 可选 PaddleOCR 所需依赖；不下载真实模型。
    from src.ocr.paddle_ocr import PaddleOcrEngine
    polygon = [[3, 5], [26, 4], [27, 14], [4, 15]]
    class V2:
        def ocr(self, pixels, cls):
            return [[(polygon, ('test', 0.98))]]
    class V3:
        def predict(self, pixels):
            return [{'rec_polys': [polygon], 'rec_texts': ['test']}]
    monkeypatch.setitem(sys.modules, 'paddleocr', SimpleNamespace(PaddleOCR=lambda lang: V3() if version == 3 else V2()))
    buf = BytesIO()
    Image.new('RGB', (80, 40)).save(buf, 'PNG')
    img = CapturedImage(buf.getvalue(), 80, 40, Rect(-11, 7, 80, 40))
    assert PaddleOcrEngine().recognize(img, ['en']).blocks == [OcrBlock('test', Rect(-8, 11, 24, 11))]
