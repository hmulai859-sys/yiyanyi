import builtins
from io import BytesIO
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

from src.config.schema import AppConfig
from src.models.types import Rect
from src.platform_factory import create_capture_backend, create_hotkey_manager, create_ocr_engine, create_translator
from src.translator.registry import TranslatorRegistry


@pytest.mark.parametrize('platform,cap,hotkey,ocr', [
    ('win32', 'win32', 'Win32HotkeyManager', 'windows'),
    ('linux', 'mss', 'CrossPlatformHotkeyManager', 'tesseract'),
    ('darwin', 'mss', 'CrossPlatformHotkeyManager', 'tesseract'),
])
def test_no_native_dependencies_needed_to_assemble(monkeypatch, platform, cap, hotkey, ocr):
    real = builtins.__import__
    def no_optional_import(name, *args, **kwargs):
        if name.split('.')[0] in {'pynput', 'mss', 'winsdk', 'winrt', 'paddleocr', 'pytesseract', 'httpx', 'win32gui'}:
            pytest.fail(f'初始化时加载了桌面依赖：{name}')
        return real(name, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', no_optional_import)
    monkeypatch.setattr(sys, 'platform', platform)
    assert create_capture_backend().name == cap
    assert type(create_hotkey_manager()).__name__ == hotkey
    assert create_ocr_engine(AppConfig().ocr_backend).name == ocr
    assert create_ocr_engine('paddle').name == 'paddle'
    assert create_ocr_engine('tesseract').name == 'tesseract'
    assert create_translator(AppConfig()).name == 'openai_compat'


def test_factory_importable_before_optional_packages():
    import subprocess
    from pathlib import Path
    probe = '''
import builtins
native = {'win32gui','winsdk','winrt','pynput','mss','paddleocr','pytesseract','httpx','Quartz','Xlib'}
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name.split('.')[0] in native:
        raise AssertionError('eager native import: ' + name)
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from src.platform_factory import create_capture_backend, create_ocr_engine
create_capture_backend(); create_ocr_engine()
'''
    subprocess.run([sys.executable, '-c', probe], cwd=Path(__file__).resolve().parents[1], check=True)


def test_wayland_reports_platform_limitation(monkeypatch):
    from src.models.types import Hotkey
    monkeypatch.setattr(sys, 'platform', 'linux')
    monkeypatch.setenv('XDG_SESSION_TYPE', 'wayland')
    with pytest.raises(RuntimeError, match='Xorg'):
        create_capture_backend().capture_fullscreen()
    with pytest.raises(RuntimeError, match='Wayland'):
        create_hotkey_manager().register(Hotkey.parse('Ctrl+T'), lambda: None)


def test_registry_accepts_custom_translator():
    registry = TranslatorRegistry()
    registry.register('local', lambda cfg: cfg.model)
    assert registry.get('local', AppConfig(model='model-x')) == 'model-x'
    with pytest.raises(KeyError):
        registry.get('undefined', AppConfig())


def test_virtual_desktop_crop_returns_correct_png_and_absolute_coordinates(monkeypatch):
    class Display:
        monitors = [dict(left=-100, top=-40, width=180, height=80)]
        def __enter__(self): return self
        def __exit__(self, *exc): pass
        def grab(self, box):
            x1, y1, x2, y2 = box
            size = x2 - x1, y2 - y1
            pixels = Image.new('RGB', size, (x1+100, y1+40, 255))
            return SimpleNamespace(rgb=pixels.tobytes(), size=size, width=size[0], height=size[1])
    def to_png(raw, size):
        buf = BytesIO()
        Image.frombytes('RGB', size, raw).save(buf, 'PNG')
        return buf.getvalue()
    monkeypatch.setitem(sys.modules, 'mss', SimpleNamespace(mss=Display, exception=SimpleNamespace(ScreenShotError=OSError)))
    monkeypatch.setitem(sys.modules, 'mss.tools', SimpleNamespace(to_png=to_png))
    cap = create_capture_backend()
    assert cap.capture_fullscreen().rect == Rect(-100, -40, 180, 80)
    shot = cap.capture_rect(Rect(-77, -30, 20, 15))
    assert shot.rect == Rect(-77, -30, 20, 15)
    with Image.open(BytesIO(shot.bitmap)) as pixels:
        assert pixels.size == (20, 15) and pixels.getpixel((0, 0)) == (23, 10, 255)
    assert cap.capture_rect(Rect(-110, -40, 20, 30)).rect == Rect(-100, -40, 10, 30)
    with pytest.raises(ValueError): cap.capture_rect(Rect(-1100, 0, 30, 20))
