"""R14: track synchronous service path while invoke is running (validation window)."""
from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

_STORE = "fg_in_flight.json"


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


def record_by_id(target_id: str) -> dict[str, Any] | None:
    row = _load().get(target_id)
    return row if isinstance(row, dict) else None


def is_in_flight(target_id: str) -> bool:
    if not target_id:
        return False
    return target_id in _load()


@contextmanager
def service_execution_in_flight(
    service_execution_id: str, execution_id: str = "", *,
    principal: dict[str, Any] | None = None, resource: dict[str, Any] | None = None,
) -> Iterator[None]:
    from .fg_idempotency import principal_binding

    binding = {"owner": principal_binding(principal) if principal is not None else None,
               "resource": resource, "operation": "SERVICE_EXECUTION"}
    data = _load()
    data[service_execution_id] = {**binding, "kind": "SERVICE_EXECUTION"}
    if execution_id:
        data[execution_id] = {**binding, "kind": "EXECUTION", "service_execution_id": service_execution_id}
    _save(data)
    try:
        yield
    finally:
        data = _load()
        data.pop(service_execution_id, None)
        if execution_id:
            data.pop(execution_id, None)
        _save(data)