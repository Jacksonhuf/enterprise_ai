"""Shared service-execution path for sync invoke and async tasks."""
from __future__ import annotations

from typing import Any

from . import e
from .errors import DeError
from .fg_context import authorization
from .fg_idempotency import (
    digest_conflict,
    get_completed,
    owner_key,
    request_digest,
    service_execution_id_for,
    save_completed,
)
from .fg_support import (
    optional_validate_delay,
    service_correlation_request_id,
    service_steps_allowed,
    validate_service_arguments,
)


def execute_service_execution(auth, idem: str, body: dict[str, Any]) -> dict[str, Any]:
    ref = body.get("service_ref") or {}
    service_id, version = ref.get("service_id"), ref.get("version")
    if not service_id or not version:
        raise DeError("INVALID_REQUEST", "An explicit service ID and version are required")
    # A completed result is not an authorization grant. Recheck before returning
    # either a cached payload or an idempotency conflict after revocation.
    auth.check("SERVICE", service_id, "service.invoke")
    body_digest = request_digest(body)
    owner = owner_key(auth.principal)
    cached = get_completed(owner, "SERVICE_EXECUTION", idem, body_digest)
    if cached:
        return cached["result"]
    if digest_conflict(owner, "SERVICE_EXECUTION", idem, body_digest):
        raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
    service_execution_id = service_execution_id_for(auth.principal, idem)
    definition = e.detail(service_id, version)
    if not any(
        s["service_id"] == service_id
        and s["version"] == version
        and s["status"] == "PUBLISHED"
        for s in e.catalog()
    ):
        raise DeError("CAPABILITY_UNAVAILABLE", "Service is not published")
    service_steps_allowed(definition)
    validate_service_arguments(definition, body.get("arguments") or {})
    from .fg_events import deliver_service_completion_events
    from .fg_in_flight import service_execution_in_flight

    current = authorization.set(auth)
    execution_id = ""
    try:
        with service_execution_in_flight(
            service_execution_id, principal=auth.principal,
            resource={"type": "SERVICE", "id": service_id, "actions": ["service.invoke"]},
        ):
            # Another request may have finished between the initial cache read and this claim.
            cached = get_completed(owner, "SERVICE_EXECUTION", idem, body_digest)
            if cached:
                return cached["result"]
            if digest_conflict(owner, "SERVICE_EXECUTION", idem, body_digest):
                raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
            try:
                optional_validate_delay(service_execution_id)
            finally:
                from .fg_abort_signal import clear_abort

                clear_abort(service_execution_id)
            result = e.invoke(
                service_id,
                version,
                body.get("arguments") or {},
                channel=body.get("channel"),
                principal=auth.native_principal(),
                correlation={
                    "request_id": service_correlation_request_id(idem),
                    "execution_namespace": service_execution_id,
                    "application_id": auth.principal.get("application_id", ""),
                },
            )
            payload = {
                "status": result["status"],
                "result": result.get("data"),
                "step_executions": result.get("steps", []),
                "evidence_refs": result.get("evidence_refs", []),
                "error": result.get("error"),
            }
            if result.get("status") == "SUCCESS":
                steps = result.get("steps") or []
                if steps:
                    execution_id = steps[-1].get("execution_id") or ""
                if not execution_id and result.get("execution_ids"):
                    execution_id = result["execution_ids"][-1]
                if execution_id:
                    deliver_service_completion_events(
                        auth.headers,
                        auth.principal,
                        service_id,
                        execution_id,
                    )
            save_completed(
                owner,
                "SERVICE_EXECUTION",
                idem,
                body_digest,
                payload,
                execution_id=execution_id,
                service_execution_id=service_execution_id,
                principal=auth.principal,
                resource={"type": "SERVICE", "id": service_id, "actions": ["service.invoke"]},
            )
            return payload
    finally:
        authorization.reset(current)
