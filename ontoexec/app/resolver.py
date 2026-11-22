"""适配器解析：按环境变量决定用 Mock 还是 HTTP 实现。

上层只调 c2() / g1()，不关心背后是谁。
"""
from __future__ import annotations

import os
from typing import Any

from .adapters import MockAuthAdapter, MockC2Adapter
from .adapters_http import HttpAuthAdapter, HttpC2Adapter

_cache: dict[str, Any] = {}


def c2() -> Any:
    mode = os.getenv("DE_C2_MODE", "mock").lower()
    if mode == "http":
        url = os.getenv("DE_C2_URL", "http://127.0.0.1:8041")
        key = f"c2:{url}"
        if key not in _cache:
            _cache[key] = HttpC2Adapter(url)
        return _cache[key]
    return _cache.setdefault("c2:mock", MockC2Adapter())


def g1() -> Any:
    from .fg_context import authorization
    if authorization.get() is not None:
        return authorization.get()
    mode = os.getenv("DE_G1_MODE", "mock").lower()
    if mode == "http":
        url = os.getenv("DE_G1_URL", "http://127.0.0.1:8042")
        key = f"g1:{url}"
        if key not in _cache:
            _cache[key] = HttpAuthAdapter(url)
        return _cache[key]
    return _cache.setdefault("g1:mock", MockAuthAdapter())


def reset() -> None:
    _cache.clear()


def mode() -> dict[str, str]:
    return {
        "c2": os.getenv("DE_C2_MODE", "mock"),
        "g1": os.getenv("DE_G1_MODE", "mock"),
        "c2_url": os.getenv("DE_C2_URL", ""),
        "g1_url": os.getenv("DE_G1_URL", ""),
    }
