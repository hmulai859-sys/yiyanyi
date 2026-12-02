"""DeepSeek 在线翻译器（OpenAI 兼容 chat/completions，标准库实现，无第三方依赖）。

- key 从 Config（环境变量 DEEPSEEK_API_KEY 或 config.json）读取，绝不硬编码。
- 整屏文本一次拼接发送（上下文保真），超出 max_chars_per_request 才分批。
- 限流：两次请求最小间隔 min_request_interval_s。
- 重试：429/5xx/超时 指数退避 + 抖动，尊重 Retry-After。
- 失败降级：返回原文，ok=False，不抛异常。
"""

from __future__ import annotations

import json
import random
import re
import threading
import time
import urllib.error
import urllib.request
from typing import List, Optional, Tuple

from ..config import DeepSeekConfig
from .base import TranslationResult, Translator

_JSON_ARRAY_RE = re.compile(r"\[[\s\S]*\]")


class DeepSeekTranslator(Translator):
    name = "deepseek"

    def __init__(
        self,
        config: Optional[DeepSeekConfig] = None,
        source: str = "auto",
        target: str = "zh-CN",
    ):
        super().__init__(source=source, target=target)
        self.cfg = config or DeepSeekConfig()
        self._last_request_ts = 0.0
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    def translate(
        self, texts: List[str], source: str = "auto", target: str = "zh-CN"
    ) -> TranslationResult:
        start = time.monotonic()
        if not texts:
            return TranslationResult(
                texts=[], ok=True, engine=self.name, latency_ms=0.0
            )
        if not self.cfg.api_key:
            # 无 key：降级保留原文，明确标记失败（但整条链路仍可跑）。
            return TranslationResult(
                texts=list(texts),
                ok=False,
                engine=self.name,
                latency_ms=0.0,
            )

        results: List[str] = [""] * len(texts)
        any_failed = False
        try:
            for start, group in self._chunk(texts):
                translated = self._translate_group(group, source, target)
                if len(translated) != len(group):
                    raise RuntimeError("翻译返回行数与输入不一致")
                for i, t in enumerate(translated):
                    results[start + i] = t
        except Exception:  # noqa: BLE001 - 整体兜底降级
            any_failed = True

        # 兜底：任何未填写的行保留原文
        for i, t in enumerate(texts):
            if not results[i]:
                results[i] = t
                any_failed = True

        return TranslationResult(
            texts=results,
            ok=not any_failed,
            engine=self.name,
            latency_ms=(time.monotonic() - start) * 1000.0,
        )

    # ------------------------------------------------------------------ #
    def _chunk(self, texts: List[str]) -> List[Tuple[int, List[str]]]:
        """按字符预算切分，尽量保留整屏上下文。返回 [(起始索引, 子列表)]。"""
        limit = max(self.cfg.max_chars_per_request, 1)
        groups: List[Tuple[int, List[str]]] = []
        cur: List[str] = []
        cur_start = 0
        cur_chars = 0
        for i, t in enumerate(texts):
            if not cur:
                cur_start = i
            tc = len(t)
            if cur and cur_chars + tc > limit:
                groups.append((cur_start, cur))
                cur = []
                cur_start = i
                cur_chars = 0
            cur.append(t)
            cur_chars += tc
        if cur:
            groups.append((cur_start, cur))
        return groups

    def _translate_group(
        self, texts: List[str], source: str, target: str
    ) -> List[str]:
        prompt = self._build_prompt(texts, source, target)
        body = {
            "model": self.cfg.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是屏幕翻译引擎。把用户给的一整屏文字一次性翻译，"
                        "保持上下文连贯，不要逐行直译导致断句。"
                        "只输出 JSON 数组，数组长度与输入行数一致，"
                        "每项是该行的译文，顺序一一对应，不要输出任何其他内容。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "stream": False,
        }
        content = self._post_with_retry(body)
        parsed = self._parse_response(content, len(texts))
        if len(parsed) != len(texts):
            # 解析失败或长度不一致：降级回原文
            return list(texts)
        return parsed

    @staticmethod
    def _build_prompt(texts: List[str], source: str, target: str) -> str:
        lines = [f"{i + 1}. {t}" for i, t in enumerate(texts)]
        header = (
            f"请把下面 {len(texts)} 行从 {source} 翻译成 {target}。"
            "输出 JSON 数组（长度必须等于行数），逐项对应：\n"
        )
        return header + "\n".join(lines)

    # ------------------------------------------------------------------ #
    def _post_with_retry(self, body: dict) -> str:
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps(body).encode("utf-8")
        last_err: Optional[_RetryableError] = None

        for attempt in range(self.cfg.max_retries + 1):
            self._throttle()
            try:
                return self._post_once(url, payload)
            except _RetryableError as e:
                last_err = e
                if attempt >= self.cfg.max_retries:
                    break
                wait = self.cfg.retry_backoff_s * (2 ** attempt) + random.uniform(0, 0.3)
                wait = min(wait, e.retry_after or 60.0)
                time.sleep(wait)
            # 非重试性异常（如 4xx、响应格式错误）直接向上抛，不做无意义重试

        raise last_err if last_err else RuntimeError("请求失败")

    def _throttle(self) -> None:
        with self._lock:
            now = time.monotonic()
            wait = self._last_request_ts + self.cfg.min_request_interval_s - now
            if wait > 0:
                time.sleep(wait)
            self._last_request_ts = time.monotonic()

    def _post_once(self, url: str, payload: bytes) -> str:
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.cfg.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.cfg.timeout_s) as resp:
                data = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            retry_after = self._parse_retry_after(e.headers)
            if e.code == 429 or e.code >= 500:
                raise _RetryableError(f"HTTP {e.code}", retry_after) from e
            # 4xx（除429）不重试，直接抛
            raise RuntimeError(f"DeepSeek API 错误 HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise _RetryableError(f"网络/超时错误: {e}") from e

        obj = json.loads(data)
        try:
            content = obj["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise RuntimeError(f"响应格式异常: {data[:300]}") from e
        return content if isinstance(content, str) else str(content)

    @staticmethod
    def _parse_retry_after(headers) -> Optional[float]:
        ra = headers.get("Retry-After") if headers else None
        if ra is None:
            return None
        try:
            return float(ra)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_response(content: str, expected: int) -> List[str]:
        """容忍模型返回的多余说明，从中提取 JSON 数组。"""
        content = (content or "").strip()
        # 1) 直接整段是 JSON 数组
        try:
            arr = json.loads(content)
            if isinstance(arr, list):
                return [str(x) for x in arr]
        except (ValueError, TypeError):
            pass
        # 2) 提取第一个 JSON 数组
        m = _JSON_ARRAY_RE.search(content)
        if m:
            try:
                arr = json.loads(m.group(0))
                if isinstance(arr, list):
                    return [str(x) for x in arr]
            except (ValueError, TypeError):
                pass
        # 3) 按行解析，去掉 "1. " 之类编号
        lines = []
        for ln in content.splitlines():
            ln = ln.strip().strip("`")
            ln = re.sub(r"^\d+[\.\)、:：\s]+", "", ln).strip()
            if ln:
                lines.append(ln)
        if len(lines) >= expected:
            return lines[:expected]
        return []


class _RetryableError(Exception):
    def __init__(self, msg: str, retry_after: Optional[float] = None):
        super().__init__(msg)
        self.retry_after = retry_after
