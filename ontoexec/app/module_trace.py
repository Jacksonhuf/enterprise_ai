"""Structured, redacted module trace log for end-to-end debugging.

Each line records one module boundary: module, action, input summary, output
summary, and result decision. Secrets and raw headers are never written.
Set DE_MODULE_TRACE=0 to disable; DE_MODULE_TRACE_LOG selects the JSONL file.
"""
from __future__ import annotations

import json
import os
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

_LOCK = threading.Lock()
_SENSITIVE = ("token", "password", "secret", "authorization", "credential", "cookie", "api_key")
_TRACE_ID: ContextVar[str | None] = ContextVar("module_trace_id", default=None)


@contextmanager
def trace_scope(trace_id: str | None):
    token = _TRACE_ID.set(trace_id)
    try:
        yield
    finally:
        _TRACE_ID.reset(token)


def current_trace_id() -> str | None:
    return _TRACE_ID.get()


def _safe(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return "..."
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:300] + ("..." if len(value) > 300 else "")
    if isinstance(value, (list, tuple)):
        return [_safe(item, depth + 1) for item in list(value)[:20]]
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:40]:
            name = str(key)
            if any(marker in name.lower() for marker in _SENSITIVE):
                result[name] = "[redacted]"
            else:
                result[name] = _safe(item, depth + 1)
        return result
    return str(value)[:300]


def record(module: str, action: str, *, input: Any = None, output: Any = None,
           result: str = "OK", execution_id: str | None = None,
           call_id: str | None = None, duration_ms: int | None = None,
           error: dict[str, Any] | None = None) -> None:
    if os.getenv("DE_MODULE_TRACE", "1").strip() == "0":
        return
    path = Path(os.getenv("DE_MODULE_TRACE_LOG", str(config.DATA_DIR / "module_trace.jsonl")))
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "module": module,
        "action": action,
        "result": result,
        **({"execution_id": execution_id} if execution_id else {}),
        **({"call_id": call_id} if call_id else {}),
        **({"trace_id": _TRACE_ID.get()} if _TRACE_ID.get() else {}),
        **({"duration_ms": duration_ms} if duration_ms is not None else {}),
        "input": _safe(input),
        "output": _safe(output),
        **({"error": _safe(error)} if error else {}),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    except OSError:
        # Tracing must never alter business execution or authorization decisions.
        pass


class timed:
    def __init__(self) -> None:
        self.started = time.perf_counter()

    @property
    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self.started) * 1000)
