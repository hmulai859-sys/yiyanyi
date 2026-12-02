"""配置加载。

key 绝不硬编码，按优先级取：
1. 环境变量（DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL / DEEPSEEK_MODEL）
2. 配置文件（SCREENTRANSLATE_CONFIG 指定的路径，或默认 config.json）
3. 内置默认值（api_key 为空 => 走 mock/离线，不会报错）
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from typing import Optional

ENV_CONFIG_PATH = "SCREENTRANSLATE_CONFIG"
ENV_API_KEY = "DEEPSEEK_API_KEY"
ENV_BASE_URL = "DEEPSEEK_BASE_URL"
ENV_MODEL = "DEEPSEEK_MODEL"


@dataclass
class DeepSeekConfig:
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    timeout_s: float = 30.0
    max_retries: int = 3
    retry_backoff_s: float = 0.8
    min_request_interval_s: float = 0.35  # 简单限流：两次请求最小间隔
    max_chars_per_request: int = 4000     # 单次请求字符上限，超出分批


@dataclass
class Config:
    source_lang: str = "auto"
    target_lang: str = "zh-CN"
    ocr_engine: str = "windows"        # windows | tesseract | mock
    translate_engine: str = "deepseek"  # deepseek | mock
    cache_ttl_s: float = 3600.0
    cache_max_entries: int = 2000
    tesseract_cmd: str = ""            # 可选：Tesseract 可执行文件路径
    deepseek: DeepSeekConfig = field(default_factory=DeepSeekConfig)

    def to_dict(self) -> dict:
        return {
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
            "ocr_engine": self.ocr_engine,
            "translate_engine": self.translate_engine,
            "cache_ttl_s": self.cache_ttl_s,
            "cache_max_entries": self.cache_max_entries,
            "tesseract_cmd": self.tesseract_cmd,
            "deepseek": {
                "api_key": self.deepseek.api_key,
                "base_url": self.deepseek.base_url,
                "model": self.deepseek.model,
                "timeout_s": self.deepseek.timeout_s,
                "max_retries": self.deepseek.max_retries,
                "retry_backoff_s": self.deepseek.retry_backoff_s,
                "min_request_interval_s": self.deepseek.min_request_interval_s,
                "max_chars_per_request": self.deepseek.max_chars_per_request,
            },
        }


def _find_default_config_path() -> Optional[str]:
    if os.environ.get(ENV_CONFIG_PATH):
        return os.environ[ENV_CONFIG_PATH]
    for cand in ("config.json",):
        if os.path.exists(cand):
            return cand
    return None


def _deep_copy_defaults(cfg: Config) -> Config:
    """基于默认值深拷贝一个 Config，便于逐项覆盖。"""
    import copy

    return copy.deepcopy(cfg)


def load_config(path: Optional[str] = None) -> Config:
    cfg = Config()

    resolved = path or _find_default_config_path()
    if resolved and os.path.exists(resolved):
        with open(resolved, "r", encoding="utf-8") as f:
            data = json.load(f)
        cfg = _apply_dict(cfg, data)

    _apply_env(cfg)
    return cfg


def _apply_dict(cfg: Config, data: dict) -> Config:
    if not isinstance(data, dict):
        return cfg

    simple = {
        "source_lang",
        "target_lang",
        "ocr_engine",
        "translate_engine",
        "cache_ttl_s",
        "cache_max_entries",
        "tesseract_cmd",
    }
    for k in simple:
        if k in data:
            setattr(cfg, k, data[k])

    ds = data.get("deepseek")
    if isinstance(ds, dict):
        for k in (
            "api_key",
            "base_url",
            "model",
            "timeout_s",
            "max_retries",
            "retry_backoff_s",
            "min_request_interval_s",
            "max_chars_per_request",
        ):
            if k in ds:
                setattr(cfg.deepseek, k, ds[k])
    return cfg


def _apply_env(cfg: Config) -> None:
    if os.environ.get(ENV_API_KEY):
        cfg.deepseek.api_key = os.environ[ENV_API_KEY]
    if os.environ.get(ENV_BASE_URL):
        cfg.deepseek.base_url = os.environ[ENV_BASE_URL]
    if os.environ.get(ENV_MODEL):
        cfg.deepseek.model = os.environ[ENV_MODEL]
