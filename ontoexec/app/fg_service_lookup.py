"""Project E execution data and trusted completion rows for FGX-07/09."""
from __future__ import annotations

from typing import Any

from .errors import DeError


_STATUSES = {"SUCCESS", "EMPTY", "PARTIAL", "FAILED"}
_ERROR_CODES = {
    "INVALID_REQUEST",
    "AUTHENTICATION_REQUIRED",
    "AUTHORIZATION_DENIED",
    "ASSET_UNAVAILABLE",
    "VERSION_INCOMPATIBLE",
    "CAPABILITY_UNAVAILABLE",
    "EXECUTION_ERROR",
    "RESOURCE_LIMIT_EXCEEDED",
    "INTERNAL_ERROR",
    "IDEMPOTENCY_CONFLICT",
    "EXECUTION_TIMEOUT",
    "CANCELLATION_NOT_SUPPORTED",
    "REFERENCE_NOT_READY",
}
_RETRYABLE_CODES = {
    "EXECUTION_ERROR",
    "RESOURCE_LIMIT_EXCEEDED",
    "EXECUTION_TIMEOUT",
    "INTERNAL_ERROR",
}


def _not_ready() -> DeError:
    return DeError(
        "REFERENCE_NOT_READY",
        "服务执行记录缺少可用的正式概要",
    )


def _error_projection(error: Any) -> dict[str, Any] | None:
    if error is None:
        return None
    if not isinstance(error, dict):
        raise _not_ready()
    code = error.get("code")
    message = error.get("message")
    retryable = error.get("retryable", code in _RETRYABLE_CODES)
    if (
        code not in _ERROR_CODES
        or not isinstance(message, str)
        or not message
        or not isinstance(retryable, bool)
    ):
        raise _not_ready()
    return {
        "code": code,
        "message": message[:512],
        "retryable": retryable,
    }


def project_service_payload(
    payload: dict[str, Any],
    *,
    service_execution_id: str,
    service_ref: dict[str, str],
    dependency_snapshot_ref: str,
) -> dict[str, Any]:
    if (
        not isinstance(service_execution_id, str)
        or not 1 <= len(service_execution_id) <= 128
        or not isinstance(service_ref, dict)
        or set(service_ref) != {"service_id", "version"}
        or any(
            not isinstance(service_ref.get(key), str)
            or not 1 <= len(service_ref[key]) <= 128
            for key in ("service_id", "version")
        )
        or not isinstance(dependency_snapshot_ref, str)
        or not 1 <= len(dependency_snapshot_ref) <= 128
        or not isinstance(payload, dict)
    ):
        raise _not_ready()

    status = payload.get("status")
    result = payload.get("result", payload.get("data"))
    if status not in _STATUSES or (
        result is not None and not isinstance(result, dict)
    ):
        raise _not_ready()

    steps = []
    raw_steps = payload.get("step_executions", payload.get("steps"))
    if not isinstance(raw_steps, list):
        raise _not_ready()
    for step in raw_steps:
        if not isinstance(step, dict):
            raise _not_ready()
        step_id = step.get("step_id") or step.get("id")
        execution_id = step.get("execution_id")
        step_status = step.get("status")
        if (
            not isinstance(step_id, str)
            or not step_id
            or not isinstance(execution_id, str)
            or not execution_id
            or step_status not in _STATUSES
        ):
            raise _not_ready()
        steps.append({
            "step_id": step_id,
            "execution_id": execution_id,
            "status": step_status,
        })

    error = _error_projection(payload.get("error"))
    response = {
        "service_execution_id": service_execution_id,
        "status": status,
        "service_ref": {
            "service_id": service_ref["service_id"],
            "version": service_ref["version"],
        },
        "dependency_snapshot_ref": dependency_snapshot_ref,
        "result": result,
        "step_executions": steps,
        "error": error,
    }
    if status in ("SUCCESS", "EMPTY"):
        response["error"] = None
    elif status == "FAILED" and error is None:
        raise _not_ready()
    elif status == "PARTIAL":
        if error is None:
            raise _not_ready()
        response["partial_reason"] = error["message"]
    return response


def project_service_execution(row: dict[str, Any]) -> dict[str, Any]:
    if row.get("operation") != "SERVICE_EXECUTION":
        raise _not_ready()
    payload = row.get("result")
    if not isinstance(payload, dict):
        raise _not_ready()
    return project_service_payload(
        payload,
        service_execution_id=row.get("service_execution_id"),
        service_ref=row.get("service_ref"),
        dependency_snapshot_ref=row.get("dependency_snapshot_ref"),
    )
