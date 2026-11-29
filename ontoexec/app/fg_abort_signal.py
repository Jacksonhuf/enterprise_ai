"""R14: cooperative abort for in-flight downstream work (validation seed)."""
from __future__ import annotations

import threading
from typing import Any

from . import config
from .config import boolean_env
from .fg_json_store import read_json, write_json

_STORE = "fg_abort_signals.json"
_lock = threading.RLock()


def _path():
    return config.DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    with _lock:
        path = _path()
        if not path.is_file():
            return {}
        data = read_json(path)
        if not isinstance(data, dict) or any(
            not isinstance(value, bool) for value in data.values()
        ):
            raise ValueError("Invalid abort signal store shape")
        return data


def _save(data: dict[str, Any]) -> None:
    with _lock:
        write_json(_path(), data)


def abort_store_status() -> str:
    try:
        _load()
    except (OSError, ValueError):
        return "UNAVAILABLE"
    return "AVAILABLE"


def async_abort_enabled() -> bool:
    return boolean_env("DE_FG_ASYNC_ABORT")


def request_abort(target_id: str) -> None:
    if not target_id:
        return
    with _lock:
        data = _load()
        data[target_id] = True
        _save(data)


def abort_requested(target_id: str) -> bool:
    if not target_id:
        return False
    with _lock:
        return bool(_load().get(target_id))


def clear_abort(target_id: str) -> None:
    if not target_id:
        return
    with _lock:
        data = _load()
        if target_id not in data:
            return
        del data[target_id]
        _save(data)
