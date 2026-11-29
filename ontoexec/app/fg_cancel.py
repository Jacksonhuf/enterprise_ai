"""R14: idempotent cancel request records (validation stub)."""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from contextlib import contextmanager
from typing import Any

from .config import DATA_DIR
from .fg_json_store import read_json, write_json

_STORE = "fg_cancel_requests.json"
_lock = threading.RLock()
_key_locks: dict[str, list[Any]] = {}
_key_locks_guard = threading.Lock()


def _path():
    return DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    with _lock:
        path = _path()
        if not path.is_file():
            return {}
        data = read_json(path)
        if not isinstance(data, dict) or any(
            not isinstance(row, dict) or not isinstance(row.get("body", {}), dict)
            for row in data.values()
        ):
            raise ValueError("Invalid cancel request store shape")
        return data


def _save(data: dict[str, Any]) -> None:
    with _lock:
        write_json(_path(), data)


def cancel_store_status() -> str:
    try:
        _load()
    except (OSError, ValueError):
        return "UNAVAILABLE"
    return "AVAILABLE"


@contextmanager
def operation_lock(key: str):
    """Serialize replay, side effects and response recording for one cancel scope."""
    with _key_locks_guard:
        state = _key_locks.setdefault(key, [threading.Lock(), 0])
        state[1] += 1
    state[0].acquire()
    try:
        yield
    finally:
        state[0].release()
        with _key_locks_guard:
            state[1] -= 1
            if state[1] == 0:
                _key_locks.pop(key, None)


def replay(idempotency_key: str) -> dict[str, Any] | None:
    if not idempotency_key:
        return None
    with _lock:
        row = _load().get(idempotency_key)
        if not row:
            return None
        return dict(row.get("body") or {})


def record(idempotency_key: str, body: dict[str, Any]) -> dict[str, Any]:
    if not idempotency_key:
        idempotency_key = "cancel_" + uuid.uuid4().hex
    with _lock:
        data = _load()
        if idempotency_key in data:
            return dict(data[idempotency_key].get("body") or {})
        data[idempotency_key] = {"body": body}
        _save(data)
        return body

def cancel_replay_key(principal: dict[str, Any], operation: str, idem: str) -> str:
    from .fg_idempotency import principal_binding

    binding = [principal_binding(principal), operation, idem]
    raw = json.dumps(binding, sort_keys=True, separators=(",", ":"))
    return "cancel_v2_" + hashlib.sha256(raw.encode()).hexdigest()
