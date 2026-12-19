"""适配器解析：按环境变量决定用 Mock 还是 HTTP 实现。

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
    if mode not in ("mock", "http", "inproc"):
        raise RuntimeError(f"{name} must be mock or http")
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
    if _mode("DE_C2_MODE") == "http":
        _http_url("DE_C2_URL")
    # inproc 的 providers 由宿主在 create_app 时注入，启动阶段不强制存在
    if _mode("DE_G1_MODE") == "http":
        _http_url("DE_G1_URL")
    if graph_mode() == "http":
        _http_url("DE_GRAPH_URL")


def graph_mode() -> str:
    mode = os.getenv("DE_GRAPH_MODE", "off").strip().lower()
    if mode not in ("off", "mock", "http"):
        raise RuntimeError("DE_GRAPH_MODE must be off, mock or http")
    return mode


def graph() -> Any:
    from .errors import DeError

    mode = graph_mode()
    if mode == "mock":
        from .adapters import GraphAdapter

        return GraphAdapter()
    if mode == "http":
        from .c1_graph_http import HttpGraphAdapter

        return HttpGraphAdapter(_http_url("DE_GRAPH_URL"))
    raise DeError("CAPABILITY_UNAVAILABLE", "Graph traversal is disabled", stage="D2")


def c2() -> Any:
    mode = _mode("DE_C2_MODE")
    if mode == "inproc":
        from .c2_inproc import InProcC2Adapter
        return _cache.setdefault("c2:inproc", InProcC2Adapter())
    if mode == "http":
        url = _http_url("DE_C2_URL")
        key = f"c2:{url}"
        if key not in _cache:
            _cache[key] = HttpC2Adapter(url)
        return _cache[key]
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


def mode() -> dict[str, Any]:
    return {
        "c2": os.getenv("DE_C2_MODE", "mock"),
        "g1": os.getenv("DE_G1_MODE", "mock"),
        "c2_url_configured": bool(os.getenv("DE_C2_URL", "")),
        "g1_url_configured": bool(os.getenv("DE_G1_URL", "")),
        "graph": graph_mode(),
        "graph_url_configured": bool(os.getenv("DE_GRAPH_URL", "")),
    }
