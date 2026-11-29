"""Project D's internal result into the frozen ExecutionResponse shape."""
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


def _not_ready() -> DeError:
    return DeError(
        "REFERENCE_NOT_READY",
        "执行结果缺少可用的正式响应字段",
    )


def _error_projection(error: Any) -> dict[str, Any] | None:
    if error is None:
        return None
    if not isinstance(error, dict):
        raise _not_ready()
    code = error.get("code")
    message = error.get("message")
    retryable = error.get("retryable")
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


def _dependencies(result: dict[str, Any]) -> list[dict[str, str]]:
    existing = result.get("actual_dependencies")
    if existing is not None:
        if not isinstance(existing, list):
            raise _not_ready()
        dependencies = []
        for dependency in existing:
            if not isinstance(dependency, dict):
                raise _not_ready()
            dependency_type = dependency.get("type")
            dependency_id = dependency.get("id")
            version = dependency.get("version")
            if (
                dependency_type not in {
                    "ASSET",
                    "MAPPING",
                    "RESOURCE",
                    "RUNTIME_CONFIG",
                }
                or not isinstance(dependency_id, str)
                or not 1 <= len(dependency_id) <= 128
                or not isinstance(version, str)
                or not 1 <= len(version) <= 128
            ):
                raise _not_ready()
            dependencies.append({
                "type": dependency_type,
                "id": dependency_id,
                "version": version,
            })
        return dependencies
    meta = result.get("meta") or {}
    asset_id = meta.get("asset_id")
    asset_version = meta.get("asset_version")
    if (
        isinstance(asset_id, str)
        and asset_id
        and isinstance(asset_version, str)
        and asset_version
    ):
        return [
            {
                "type": "ASSET",
                "id": asset_id,
                "version": asset_version,
            }
        ]
    return []


def project_direct_execution(result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise _not_ready()
    execution_id = result.get("execution_id")
    status = result.get("status")
    if (
        not isinstance(execution_id, str)
        or not 1 <= len(execution_id) <= 128
        or status not in _STATUSES
    ):
        raise _not_ready()

    value = result.get("result", result.get("data"))
    if value is not None and not isinstance(value, dict):
        raise _not_ready()
    dependencies = _dependencies(result)
    evidence = result.get("evidence_ref")
    if evidence is None:
        evidence = {"execution_id": execution_id}
    elif isinstance(evidence, str):
        evidence = {"execution_id": execution_id}
    elif isinstance(evidence, dict):
        evidence_execution_id = evidence.get("execution_id")
        if (
            not isinstance(evidence_execution_id, str)
            or not 1 <= len(evidence_execution_id) <= 128
            or evidence_execution_id != execution_id
        ):
            raise _not_ready()
        evidence = {"execution_id": evidence_execution_id}
    else:
        raise _not_ready()
    error = _error_projection(result.get("error"))
    response = {
        "execution_id": execution_id,
        "status": status,
        "result": value,
        "actual_dependencies": dependencies,
        "evidence_ref": evidence,
        "error": error,
    }
    if status in ("SUCCESS", "EMPTY"):
        response["error"] = None
    elif status == "FAILED" and error is None:
        raise _not_ready()
    elif status == "PARTIAL":
        if error is not None:
            response["partial_reason"] = error["message"]
        elif isinstance(value, dict) and value.get("truncated") is True:
            response["partial_reason"] = "Result truncated by execution limit."
        else:
            raise _not_ready()
    return response
