"""组装接口对象；导入和构造不访问桌面、不加载 OCR 模型或连接网络。"""
from __future__ import annotations

import sys

from src.capture.base import CaptureBackend
from src.capture.cross_platform_capture import CrossPlatformCaptureBackend
from src.capture.win32_capture import Win32CaptureBackend
from src.config.schema import AppConfig
from src.hotkey.base import HotkeyManager
from src.hotkey.cross_platform_hotkey import CrossPlatformHotkeyManager
from src.hotkey.win32_hotkey import Win32HotkeyManager
from src.ocr.base import OcrEngine
from src.ocr.paddle_ocr import PaddleOcrEngine
from src.ocr.tesseract_ocr import TesseractOcrEngine
from src.ocr.windows_ocr import WindowsOcrEngine
from src.translator.base import Translator
from src.translator.registry import get_default_registry


def create_capture_backend() -> CaptureBackend:
    return Win32CaptureBackend() if sys.platform == 'win32' else CrossPlatformCaptureBackend()


def create_hotkey_manager() -> HotkeyManager:
    return Win32HotkeyManager() if sys.platform == 'win32' else CrossPlatformHotkeyManager()


def create_ocr_engine(backend: str = 'auto') -> OcrEngine:
    if backend in ('windows', 'auto'):
        return WindowsOcrEngine() if sys.platform == 'win32' else TesseractOcrEngine()
    if backend == 'tesseract':
        return TesseractOcrEngine()
    if backend == 'paddle':
        return PaddleOcrEngine()
    raise ValueError('不支持此 OCR 后端。')


def create_translator(cfg: AppConfig) -> Translator:
    return get_default_registry().get(cfg.translator_provider, cfg)
