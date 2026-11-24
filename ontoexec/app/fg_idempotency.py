"""FGX-14 seed: service/execution idempotency and lookup for fg_api."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from typing import Any

from .config import DATA_DIR

_STORE_NAME = "fg_idempotency.json"
_write_lock = threading.Lock()


def _path():
    return DATA_DIR / _STORE_NAME


def _load() -> dict[str, Any]:
    path = _path()
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid completion cache shape")
    return data


def _save(data: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DATA_DIR,
                                         prefix="fg_idempotency-", suffix=".tmp", delete=False) as handle:
            temporary = handle.name
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, _path())
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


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
    principal: dict[str, Any] | None = None,
    resource: dict[str, Any] | None = None,
) -> None:
    with _write_lock:
        data = _load()
        data[_record_key(owner, operation, idem_key)] = {
            "operation": operation,
            "owner": principal_binding(principal) if principal is not None else None,
            "resource": resource,
            "digest": digest,
            "execution_id": execution_id,
            "service_execution_id": service_execution_id,
            "result": result,
        }
        _save(data)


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
