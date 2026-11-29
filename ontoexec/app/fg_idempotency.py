"""FGX-14 seed: service/execution idempotency and lookup for fg_api."""
from __future__ import annotations

import hashlib
import json
import threading
from typing import Any

from .config import DATA_DIR
from .fg_json_store import read_json, write_json

_STORE_NAME = "fg_idempotency.json"
_write_lock = threading.RLock()


def _valid_pending_event_batch(value: Any) -> bool:
    if not isinstance(value, list) or not value:
        return False
    for item in value:
        if (
            not isinstance(item, dict)
            or item.get("kind") not in ("audit-events", "usage-events")
            or not isinstance(item.get("event"), dict)
            or not isinstance(item["event"].get("event_id"), str)
            or not item["event"]["event_id"]
        ):
            return False
    return True


def _path():
    return DATA_DIR / _STORE_NAME


def _load() -> dict[str, Any]:
    with _write_lock:
        path = _path()
        if not path.is_file():
            return {}
        data = read_json(path)
        if not isinstance(data, dict) or any(
            not isinstance(row, dict) for row in data.values()
        ):
            raise ValueError("Invalid completion cache shape")
        for row in data.values():
            if (
                "pending_completion_events" in row
                and not _valid_pending_event_batch(
                    row["pending_completion_events"]
                )
            ):
                raise ValueError("Invalid pending completion events")
        return data


def _save(data: dict[str, Any]) -> None:
    with _write_lock:
        write_json(_path(), data)


def completion_store_status() -> str:
    """Read-only availability probe for the trusted completion cache."""
    try:
        _load()
    except (OSError, ValueError):
        return "UNAVAILABLE"
    return "AVAILABLE"


def principal_binding(principal: dict[str, Any]) -> dict[str, str]:
    return {k: str(principal.get(k) or "") for k in
            ("tenant_id", "application_id", "actor_user_id")}


def record_for(owner: str, operation: str, idem_key: str) -> dict[str, Any] | None:
    row = _load().get(_record_key(owner, operation, idem_key))
    return row if isinstance(row, dict) and row.get("operation") == operation else None


def owner_key(principal: dict[str, Any]) -> str:
    return ":".join(
        str(principal.get(k) or "")
        for k in ("tenant_id", "application_id", "actor_user_id")
    )


def service_execution_id_for(principal: dict[str, Any], idem_key: str) -> str:
    """Scope cancellation/in-flight identifiers to the full trusted caller and key."""
    binding = {key: str(principal.get(key) or "") for key in
               ("tenant_id", "actor_user_id", "application_id")}
    raw = json.dumps([binding, idem_key], sort_keys=True, separators=(",", ":"))
    return "svc_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def direct_request_id_for(principal: dict[str, Any], idem_key: str) -> str:
    """Internal claim ID scoped like the completion cache, independent of release/turn."""
    raw = json.dumps([principal_binding(principal), idem_key], sort_keys=True, separators=(",", ":"))
    return "dreq_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def request_digest(body: dict[str, Any]) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


def _record_key(owner: str, operation: str, idem_key: str) -> str:
    return f"{owner}:{operation}:{idem_key}"


def get_completed(owner: str, operation: str, idem_key: str, digest: str) -> dict[str, Any] | None:
    row = _load().get(_record_key(owner, operation, idem_key))
    if not row or row.get("digest") != digest or row.get("operation") != operation:
        return None
    return row


def digest_conflict(owner: str, operation: str, idem_key: str, digest: str) -> bool:
    row = _load().get(_record_key(owner, operation, idem_key))
    return bool(row and row.get("digest") != digest)


def save_completed(
    owner: str,
    operation: str,
    idem_key: str,
    digest: str,
    result: dict[str, Any],
    execution_id: str = "",
    service_execution_id: str = "",
    service_ref: dict[str, str] | None = None,
    dependency_snapshot_ref: str = "",
    principal: dict[str, Any] | None = None,
    resource: dict[str, Any] | None = None,
    pending_completion_events: list[dict[str, Any]] | None = None,
) -> None:
    with _write_lock:
        data = _load()
        row = {
            "operation": operation,
            "owner": principal_binding(principal) if principal is not None else None,
            "resource": resource,
            "digest": digest,
            "execution_id": execution_id,
            "service_execution_id": service_execution_id,
            "service_ref": service_ref,
            "dependency_snapshot_ref": dependency_snapshot_ref,
            "result": result,
        }
        if pending_completion_events:
            row["pending_completion_events"] = pending_completion_events
        data[_record_key(owner, operation, idem_key)] = row
        _save(data)


def pending_completion_events() -> list[tuple[str, dict[str, Any]]]:
    """Return completion rows that still need their staged event batch enqueued."""
    with _write_lock:
        return [
            (record_key, row)
            for record_key, row in _load().items()
            if isinstance(row.get("pending_completion_events"), list)
            and row["pending_completion_events"]
        ]


def completion_recovery_pending_count() -> int | None:
    try:
        return len(pending_completion_events())
    except (OSError, ValueError):
        return None


def clear_pending_completion_events(record_key: str, digest: str) -> None:
    with _write_lock:
        data = _load()
        row = data.get(record_key)
        if not isinstance(row, dict) or row.get("digest") != digest:
            return
        row.pop("pending_completion_events", None)
        _save(data)


def clear_completed_pending_events(
    owner: str,
    operation: str,
    idem_key: str,
    digest: str,
) -> None:
    clear_pending_completion_events(
        _record_key(owner, operation, idem_key),
        digest,
    )


def execution_record_by_id(target_id: str) -> dict[str, Any] | None:
    """Return an idempotency row keyed by execution_id or service_execution_id."""
    if not target_id:
        return None
    for row in _load().values():
        if row.get("execution_id") == target_id or row.get("service_execution_id") == target_id:
            return row
    return None


def lookup(owner: str, operation: str, idem_key: str, digest: str) -> dict[str, Any]:
    row = get_completed(owner, operation, idem_key, digest)
    if not row:
        return {
            "operation": operation,
            "state": "UNKNOWN",
            "safe_to_resubmit_same_key": False,
        }
    if operation == "DIRECT_EXECUTION":
        return {
            "operation": operation,
            "state": "COMPLETED",
            "execution_id": row.get("execution_id", ""),
            "execution_result": row.get("result"),
            "safe_to_resubmit_same_key": False,
        }
    return {
        "operation": operation,
        "state": "COMPLETED",
        "service_execution_id": row.get("service_execution_id", ""),
        "service_result": row.get("result"),
        "safe_to_resubmit_same_key": False,
    }
