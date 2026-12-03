"""本地 JSON 配置。临时文件与目标同目录，替换时不会留下半份配置。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Protocol

from src.config.schema import AppConfig
from src.config.secrets import SecretStore, SecretStoreError, create_secret_store


class ConfigStore(Protocol):
    warning: str | None

    def load(self) -> AppConfig: ...
    def read_api_key(self, provider: str) -> str | None: ...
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
    def __init__(self, path: str | Path | None = None, *, secret_store: SecretStore | None = None) -> None:
        self.path = Path(path) if path is not None else default_config_path()
        self._secrets = secret_store if secret_store is not None else create_secret_store()
        self.warning: str | None = None

    def read_api_key(self, provider: str) -> str | None:
        """返回已保存的 key 或 None；凭据库不可用则抛 SecretStoreError。"""
        return self._secrets.get(provider)

    def _read_json(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict) or not isinstance(data.get("api_key", ""), str):
            raise ValueError("无效的配置对象。")
        return data

    def _replace_key(self, provider: str, key: str | None) -> str | None:
        previous = self.read_api_key(provider)
        if previous != key:
            if key is None:
                self._secrets.delete(provider)
            else:
                self._secrets.set(provider, key)
            if self.read_api_key(provider) != key:
                raise SecretStoreError("无法确认系统凭据库已更新 API Key。")
        return previous

    def load(self) -> AppConfig:
        self.warning = None
        try:
            data = self._read_json()
            cfg = AppConfig.from_dict(data)
        except ValueError:
            raise ValueError("配置文件格式有误，未覆盖原文件；请修复或重新保存。") from None

        legacy = data.pop("api_key", None)
        if legacy is not None:
            if legacy:
                cfg.api_key = legacy
                try:
                    self._replace_key(cfg.translator_provider, legacy)
                except SecretStoreError as exc:
                    self.warning = f"{exc} 旧配置中的明文未删除，本次仍可使用原密钥翻译。"
                    return cfg
            try:
                self._write_json(data)
            except OSError:
                self.warning = "无法从旧配置文件中移除 API Key 字段，请检查文件权限后重试。"
            if legacy:
                return cfg
        try:
            cfg.api_key = self.read_api_key(cfg.translator_provider) or ""
        except SecretStoreError as exc:
            self.warning = str(exc) if not self.warning else f"{self.warning} {exc}"
        return cfg

    def save(self, cfg: AppConfig) -> None:
        # 即使未先 load 或用户切换了提供商，也不能抹掉尚未成功迁移的旧密钥。
        try:
            old = self._read_json()
        except ValueError:
            old = {}  # 用户显式重新保存可修复损坏的 JSON。
        if legacy := old.get("api_key"):
            provider = old.get("translator_provider", AppConfig.translator_provider)
            if not isinstance(provider, str):
                raise ValueError("旧配置中的提供商无效，无法迁移密钥；未覆盖原文件。")
            self._replace_key(provider, legacy)
        key = cfg.api_key or None
        previous = self._replace_key(cfg.translator_provider, key)
        try:
            self._write_json(cfg.to_dict())
        except OSError:
            # 文件与凭据库没有共同事务。保存失败时恢复原凭据，尤其不能误删它。
            if previous != key:
                try:
                    self._replace_key(cfg.translator_provider, previous)
                except SecretStoreError:
                    raise SecretStoreError("配置未保存，且无法恢复原凭据；请检查系统凭据库。") from None
            raise
        self.warning = None

    def _write_json(self, data: dict) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".config-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False, indent=2)
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(tmp, self.path)
        finally:
            Path(tmp).unlink(missing_ok=True)
