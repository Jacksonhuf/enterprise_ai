"""R14: cooperative abort for in-flight downstream work (validation seed)."""
from __future__ import annotations

import json
import os
from typing import Any

from . import config

_STORE = "fg_abort_signals.json"


def _path():
    return config.DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    path = _path()
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save(data: dict[str, Any]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def async_abort_enabled() -> bool:
    v = os.getenv("DE_FG_ASYNC_ABORT", "").strip().lower()
    return v in ("1", "true", "yes")


def request_abort(target_id: str) -> None:
    if not target_id:
        return
    data = _load()
    data[target_id] = True
    _save(data)


def abort_requested(target_id: str) -> bool:
    if not target_id:
        return False
    return bool(_load().get(target_id))


def clear_abort(target_id: str) -> None:
    if not target_id:
        return
    data = _load()
    if target_id not in data:
        return
    del data[target_id]
    _save(data)