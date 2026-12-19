"""Shared service-execution path for sync invoke and async tasks."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from . import e
from .errors import DeError
from .fg_context import authorization
from .fg_service_lookup import project_service_execution, project_service_payload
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
    validate_correlation_binding,
    validate_finite_json_numbers,
    validate_principal_binding,
    require_application_principal,
    service_correlation_request_id,
    service_steps_allowed,
    validate_service_arguments,
)


def dependency_snapshot_ref(result: dict[str, Any]) -> str:
    snapshot = (result.get("service") or {}).get("dep_snapshot") or {}
    canonical = json.dumps(
        snapshot,
        sort_keys=True,
        separators=(",", ":"),
    )
    return "snapshot_" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def execute_service_execution(auth, idem: str, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise DeError("INVALID_REQUEST", "service execution body must be an object")
    validate_finite_json_numbers(body)
    require_application_principal(auth.principal)
    service_correlation_request_id(idem)
    ref = body.get("service_ref") or {}
    if not isinstance(ref, dict):
        raise DeError("INVALID_REQUEST", "service_ref must be an object")
    service_id, version = ref.get("service_id"), ref.get("version")
    if (
        not isinstance(service_id, str)
        or not service_id.strip()
        or not isinstance(version, str)
        or not version.strip()
    ):
        raise DeError("INVALID_REQUEST", "An explicit service ID and version are required")
    # A completed result is not an authorization grant. Recheck before returning
    # either a cached payload or an idempotency conflict after revocation.
    auth.check("SERVICE", service_id, "service.invoke")
    validate_correlation_binding(
        auth.principal,
        body.get("correlation_context"),
    )
    validate_principal_binding(auth.principal, body.get("principal_context"))
    body_digest = request_digest(body)
    owner = owner_key(auth.principal)
    definition = e.detail(service_id, version)
    graph_query = any(
        step.get("capability_type") == "GRAPH_QUERY" for step in definition.get("steps", ())
    )
    cached = get_completed(owner, "SERVICE_EXECUTION", idem, body_digest)
    if cached:
        if graph_query:
            raise DeError("REFERENCE_NOT_READY", "Use a new idempotency key for a fresh C1 graph read")
        return project_service_execution(cached)
    if digest_conflict(owner, "SERVICE_EXECUTION", idem, body_digest):
        raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
    service_execution_id = service_execution_id_for(auth.principal, idem)
    if not any(
        s["service_id"] == service_id
        and s["version"] == version
        and s["status"] == "PUBLISHED"
        for s in e.catalog()
    ):
        raise DeError("CAPABILITY_UNAVAILABLE", "Service is not published")
    service_steps_allowed(definition)
    validate_service_arguments(definition, body.get("arguments") or {})
    from .fg_events import (
        deliver_staged_completion_events,
        service_completion_events,
    )
    from .fg_idempotency import clear_completed_pending_events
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
                if graph_query:
                    raise DeError("REFERENCE_NOT_READY", "Use a new idempotency key for a fresh C1 graph read")
                return project_service_execution(cached)
            if digest_conflict(owner, "SERVICE_EXECUTION", idem, body_digest):
                raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
            try:
                optional_validate_delay(service_execution_id)
            finally:
                from .fg_abort_signal import clear_abort

                clear_abort(service_execution_id)
            from .module_trace import record, timed, trace_scope

            clock = timed()
            trace_id = getattr(auth, "headers", {}).get("X-Request-ID") or service_execution_id
            try:
                with trace_scope(trace_id):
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
                            "application_release_id": auth.principal.get("application_release_id"),
                            "turn_id": auth.principal.get("turn_id"),
                            "assistant_message_id": (body.get("correlation_context") or {}).get("assistant_message_id"),
                            "tool_call_id": (body.get("correlation_context") or {}).get("tool_call_id"),
                            "plan_step_key": (body.get("correlation_context") or {}).get("plan_step_key"),
                            "plan": body.get("plan"),
                            "step": body.get("step"),
                        },
                    )
            except DeError as error:
                with trace_scope(trace_id):
                    record("D/E", "service_invoke", input={"service_id": service_id, "version": version},
                           result="ERROR", error={"code": error.code},
                           call_id=service_execution_id, duration_ms=clock.elapsed_ms)
                raise
            with trace_scope(trace_id):
                record("D/E", "service_invoke", input={"service_id": service_id, "version": version},
                       output={"status": result.get("status"),
                               "steps": [step.get("status") for step in (result.get("steps") or [])],
                               "execution_ids": result.get("execution_ids") or []},
                       result=result.get("status") or "ERROR",
                       call_id=service_execution_id, duration_ms=clock.elapsed_ms)
            service_ref = {
                "service_id": service_id,
                "version": version,
            }
            snapshot_ref = dependency_snapshot_ref(result)
            payload = project_service_payload(
                result,
                service_execution_id=service_execution_id,
                service_ref=service_ref,
                dependency_snapshot_ref=snapshot_ref,
            )
            staged_events = []
            steps = result.get("steps") or []
            if steps:
                execution_id = steps[-1].get("execution_id") or ""
            if not execution_id and result.get("execution_ids"):
                execution_id = result["execution_ids"][-1]
            audit, usage = service_completion_events(
                auth.principal,
                service_id,
                service_execution_id,
                execution_id or None,
                status=payload["status"],
            )
            staged_events = [
                {"kind": "audit-events", "event": audit},
                {"kind": "usage-events", "event": usage},
            ]
            save_completed(
                owner,
                "SERVICE_EXECUTION",
                idem,
                body_digest,
                payload,
                execution_id=execution_id,
                service_execution_id=service_execution_id,
                service_ref=service_ref,
                dependency_snapshot_ref=snapshot_ref,
                principal=auth.principal,
                resource={"type": "SERVICE", "id": service_id, "actions": ["service.invoke"]},
                pending_completion_events=staged_events,
            )
            if staged_events:
                try:
                    deliver_staged_completion_events([
                        (item["kind"], item["event"])
                        for item in staged_events
                    ])
                    clear_completed_pending_events(
                        owner,
                        "SERVICE_EXECUTION",
                        idem,
                        body_digest,
                    )
                except (OSError, ValueError):
                    # The staged pair remains attached to the completed row and will
                    # be recovered by startup or the outbox worker.
                    pass
            return payload
    finally:
        authorization.reset(current)
