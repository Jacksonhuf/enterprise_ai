"""R14: track synchronous service path while invoke is running (validation window)."""
from __future__ import annotations

import json
import os
import tempfile
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

_STORE = "fg_in_flight.json"
_lock = threading.RLock()


def _path():
    return config.DATA_DIR / _STORE


def _load() -> dict[str, Any]:
    path = _path()
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(not isinstance(row, dict) for row in data.values()):
        raise ValueError("Invalid in-flight journal shape")
    return data


def _save(data: dict[str, Any]) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config.DATA_DIR,
                                         prefix="fg_in_flight-", suffix=".tmp", delete=False) as handle:
            temporary = handle.name
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, _path())
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def record_by_id(target_id: str) -> dict[str, Any] | None:
    with _lock:
        row = _load().get(target_id)
    return row if isinstance(row, dict) else None


def is_in_flight(target_id: str) -> bool:
    if not target_id:
        return False
    row = record_by_id(target_id)
    return row is not None and row.get("state", "RUNNING") == "RUNNING"


def reconcile_interrupted_services() -> None:
    """Caller holds the runtime lease; leftovers cannot be live local workers."""
    with _lock:
        data = _load()
        changed = False
        for row in data.values():
            if row.get("state") not in ("INTERRUPTED", "UNCERTAIN"):
                row["state"] = "INTERRUPTED"
                changed = True
        if changed:
            _save(data)


@contextmanager
def service_execution_in_flight(
    service_execution_id: str, execution_id: str = "", *,
    principal: dict[str, Any] | None = None, resource: dict[str, Any] | None = None,
) -> Iterator[None]:
    from .fg_idempotency import principal_binding
    from .fg_sync_runtime import acquire_service_lease
    from .errors import DeError

    binding = {"owner": principal_binding(principal) if principal is not None else None,
               "resource": resource, "operation": "SERVICE_EXECUTION", "state": "RUNNING"}
    lease = acquire_service_lease()
    try:
        with _lock:
            data = _load()
            if service_execution_id in data or execution_id and execution_id in data:
                raise DeError("VERSION_INCOMPATIBLE", "原执行仍在运行或结果未知，禁止重复派发",
                              detail={"recovery_required": True, "safe_to_resubmit_same_key": False})
            data[service_execution_id] = {**binding, "kind": "SERVICE_EXECUTION"}
            if execution_id:
                data[execution_id] = {**binding, "kind": "EXECUTION", "service_execution_id": service_execution_id}
            _save(data)
        try:
            yield
        except BaseException:
            # A thrown response/transport error does not prove that no business effect occurred.
            with _lock:
                data = _load()
                for target in (service_execution_id, execution_id):
                    if target in data:
                        data[target]["state"] = "UNCERTAIN"
                _save(data)
            raise
        else:
            with _lock:
                data = _load()
                data.pop(service_execution_id, None)
                if execution_id:
                    data.pop(execution_id, None)
                _save(data)
    finally:
        if lease is not None:
            os.close(lease)
