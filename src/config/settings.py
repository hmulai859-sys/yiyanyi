"""本地 JSON 配置。临时文件与目标同目录，替换时不会留下半份配置。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Protocol

from src.config.schema import AppConfig


class ConfigStore(Protocol):
    def load(self) -> AppConfig: ...
    def save(self, cfg: AppConfig) -> None: ...


def default_config_path() -> Path:
    if sys.platform == "win32":
        parent = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    elif sys.platform == "darwin":
        parent = Path.home() / "Library/Application Support"
    else:
        parent = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return parent / "ScreenTranslator" / "config.json"


class JsonConfigStore(ConfigStore):
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_config_path()

    def load(self) -> AppConfig:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return AppConfig.from_dict(data)
        except FileNotFoundError:
            return AppConfig()
        except (ValueError, TypeError):
            raise ValueError("配置文件格式有误，未覆盖原文件；请修复或重新保存。") from None

    def save(self, cfg: AppConfig) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".config-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fp:
                json.dump(cfg.to_dict(), fp, ensure_ascii=False, indent=2)
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)
