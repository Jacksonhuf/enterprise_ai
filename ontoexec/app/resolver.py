"""适配器解析：按环境变量决定用 Mock、HTTP 还是 INT-02 AbcProviders。

上层只调 c2() / g1()，不关心背后是谁。
"""
from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit

from .adapters import MockAuthAdapter, MockC2Adapter
from .adapters_http import HttpAuthAdapter, HttpC2Adapter

_cache: dict[str, Any] = {}


def _mode(name: str) -> str:
    mode = os.getenv(name, "mock").strip().lower()
    allowed = ("mock", "http") if name != "DE_C2_MODE" else ("mock", "http", "abc")
    if mode not in allowed:
        raise RuntimeError(f"{name} must be {' or '.join(allowed)}")
    return mode


def _http_url(name: str) -> str:
    url = os.getenv(name, "").strip()
    if not url:
        raise RuntimeError(f"{name} is required when its mode is http")
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            f"{name} must be an HTTP(S) base URL without userinfo, query or fragment"
        )
    return url.rstrip("/")


def validate_config() -> None:
    mode = _mode("DE_C2_MODE")
    if mode == "http":
        _http_url("DE_C2_URL")
    if mode == "abc":
        # Providers are injected by the trusted host; startup only validates the
        # mode token. Missing providers fail closed at execute time.
        pass
    if _mode("DE_G1_MODE") == "http":
        _http_url("DE_G1_URL")


def c2() -> Any:
    mode = _mode("DE_C2_MODE")
    if mode == "http":
        url = _http_url("DE_C2_URL")
        key = f"c2:{url}"
        if key not in _cache:
            _cache[key] = HttpC2Adapter(url)
        return _cache[key]
    if mode == "abc":
        from .abc_c2 import AbcC2Adapter

        return _cache.setdefault("c2:abc", AbcC2Adapter())
    return _cache.setdefault("c2:mock", MockC2Adapter())


def g1() -> Any:
    from .fg_context import authorization
    if authorization.get() is not None:
        return authorization.get()
    mode = _mode("DE_G1_MODE")
    if mode == "http":
        url = _http_url("DE_G1_URL")
        key = f"g1:{url}"
        if key not in _cache:
            _cache[key] = HttpAuthAdapter(url)
        return _cache[key]
    return _cache.setdefault("g1:mock", MockAuthAdapter())


def reset() -> None:
    _cache.clear()
    from . import abc_c2

    abc_c2.clear_providers()


def mode() -> dict[str, Any]:
    from . import abc_c2

    return {
        "c2": os.getenv("DE_C2_MODE", "mock"),
        "g1": os.getenv("DE_G1_MODE", "mock"),
        "c2_url_configured": bool(os.getenv("DE_C2_URL", "")),
        "g1_url_configured": bool(os.getenv("DE_G1_URL", "")),
        "abc_providers_ready": abc_c2.providers_ready(),
    }
