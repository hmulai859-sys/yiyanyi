"""共享数据模型：所有模块都依赖这里，禁止反向依赖。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """屏幕坐标系下的矩形区域（物理像素）。"""
    x: int
    y: int
    width: int
    height: int


@dataclass
class CapturedImage:
    """一次截屏结果。bitmap 为 PNG 编码字节，rect 为该图在屏幕上的位置。"""
    bitmap: bytes
    width: int
    height: int
    rect: Rect


@dataclass
class OcrBlock:
    """OCR 识别出的一个文本块及其屏幕位置。"""
    text: str
    rect: Rect


@dataclass
class OcrResult:
    """一次 OCR 的结果。"""
    blocks: list[OcrBlock]
    language: str
    engine: str


@dataclass
class TranslatedBlock:
    """覆盖层要绘制的一块译文；rect 沿用对应 OCR 块的坐标。"""
    source_text: str
    translated_text: str
    rect: Rect


@dataclass(frozen=True)
class Hotkey:
    """全局热键描述。modifiers 规范化为小写，如 ("ctrl","alt")；key 如 "t" 或 "f9"。"""
    modifiers: tuple[str, ...]
    key: str

    def __str__(self) -> str:
        parts = [m.capitalize() for m in self.modifiers] + [self.key.upper()]
        return "+".join(parts)

    @classmethod
    def parse(cls, s: str) -> "Hotkey":
        """从 "Ctrl+Alt+T" 这样的字符串解析。"""
        parts = [p.strip().lower() for p in s.split("+")]
        if not parts or any(not p for p in parts):
            raise ValueError(f"无效热键：{s!r}")
        aliases = {"control": "ctrl", "option": "alt", "cmd": "win", "meta": "win", "super": "win"}
        mods = [aliases.get(part, part) for part in parts[:-1]]
        key = parts[-1]
        supported = set("abcdefghijklmnopqrstuvwxyz0123456789") | {
            *(f"f{i}" for i in range(1, 25)), "space", "tab", "enter", "esc",
            "home", "end", "insert", "delete", "left", "right", "up", "down",
            "pageup", "pagedown", "backspace",
        }
        if (set(mods) - {"alt", "ctrl", "shift", "win"} or len(set(mods)) != len(mods)
                or key not in supported):
            raise ValueError("不支持此热键。示例：Ctrl+Alt+T、F9。")
        return cls(modifiers=tuple(sorted(mods)), key=key)
