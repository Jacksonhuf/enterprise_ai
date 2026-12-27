"""Recover only a trusted execution record after checking current permissions."""
from __future__ import annotations

import re

from .errors import DeError
from .fg_cancel_intent import enrich_lookup
from .fg_idempotency import owner_key, principal_binding, record_for


def recover_completed(auth, operation: str, idem_key: str, digest: str) -> dict:
    if (not isinstance(idem_key, str) or not 1 <= len(idem_key) <= 256
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
        raise DeError("INVALID_REQUEST", "恢复参数无效")
    result = {"operation": operation, "state": "UNKNOWN", "safe_to_resubmit_same_key": False}
    row = record_for(owner_key(auth.principal), operation, idem_key)
    if row is None:
        return result
    authorize_execution_record(auth, row)
    if row.get("digest") != digest:
        raise DeError("IDEMPOTENCY_CONFLICT", "原请求摘要不一致")
    direct = operation == "DIRECT_EXECUTION"
    if direct:
        from .formal_execution import check_cached
        check_cached(auth, row)
    result.update(state="COMPLETED")
    result["execution_id" if direct else "service_execution_id"] = row.get(
        "execution_id" if direct else "service_execution_id", "")
    result["execution_result" if direct else "service_result"] = row.get("result")
    # Caller-supplied execution IDs cannot select another execution's intent.
    return enrich_lookup(operation, result, {
        "execution_id": row.get("execution_id", ""),
        "service_execution_id": row.get("service_execution_id", ""),
    })


def authorize_execution_record(auth, row: dict) -> None:
    """Check trusted ownership and current resource access before any replay/effect."""
    owner = principal_binding(auth.principal)
    resource = row.get("resource")
    operation = row.get("operation")
    direct = operation == "DIRECT_EXECUTION"
    allowed = [["execution.invoke"], ["execution.invoke", "asset.context.read"]] if direct else [["service.invoke"]]
    if (operation not in ("DIRECT_EXECUTION", "SERVICE_EXECUTION")
            or not all(owner.values()) or row.get("owner") != owner
            or not isinstance(resource, dict)
            or resource.get("type") != ("ASSET" if direct else "SERVICE")
            or not isinstance(resource.get("id"), str) or not resource["id"]
            or resource.get("actions") not in allowed):
        raise DeError("ASSET_UNAVAILABLE", "执行记录不可用")
    for action in resource["actions"]:
        auth.check(resource["type"], resource["id"], action)
