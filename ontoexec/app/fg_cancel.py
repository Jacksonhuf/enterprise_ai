"""R14: idempotent cancel request records (validation stub)."""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from .config import DATA_DIR

_STORE = "fg_cancel_requests.json"


def _path():
    return DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    path = _path()
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save(data: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _path().write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def replay(idempotency_key: str) -> dict[str, Any] | None:
    if not idempotency_key:
        return None
    row = _load().get(idempotency_key)
    if not row:
        return None
    return dict(row.get("body") or {})


def record(idempotency_key: str, body: dict[str, Any]) -> dict[str, Any]:
    if not idempotency_key:
        idempotency_key = "cancel_" + uuid.uuid4().hex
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
