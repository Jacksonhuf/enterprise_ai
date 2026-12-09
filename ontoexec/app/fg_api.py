"""F/G-only entry point. No mock routes, demo data bootstrap or C2 fallback.

Run uvicorn app.fg_api:app from ontoexec. Default DE_FG_DOWNSTREAM=rules keeps pure-input rules only.
Set DE_FG_DOWNSTREAM=integrated to enable full D capabilities (A/B/C bootstrap, HTTP adapters).
"""
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import logging
import os
import re
import uuid
from urllib.parse import urlsplit

import httpx
from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse

from . import asset_resolver, d, e, resolver, scenario, store
from .config import DATA_DIR, boolean_env, startup_bootstrap_enabled
from .errors import DeError
from .fg_context import authorization
from .fg_events import (
    deliver_staged_completion_events,
    deliver_service_completion_events,
    direct_completion_events,
    event_delivery_batch_size,
    flush_event_outbox,
    outbox_delivery_snapshot,
)
from .fg_json_store import loads_json
from .fg_execution_response import project_direct_execution
from .fg_idempotency import (
    clear_completed_pending_events,
    digest_conflict,
    direct_request_id_for,
    get_completed,
    owner_key,
    request_digest,
    save_completed,
)
from .fg_operations import build_operations_status
from .fg_support import (
    ASSET_CONTEXT_REQUEST,
    CANCEL_REQUEST,
    DISCOVER_ASSETS_REQUEST,
    DISCOVER_SERVICES_REQUEST,
    EXECUTION_REQUEST_COMPAT,
    EXECUTION_LOOKUP_REQUEST,
    FG_ASSET_CATALOG,
    REFERENCE_VALIDATION_REQUEST,
    SERVICE_EXECUTION_REQUEST,
    asset_context_items,
    downstream_integrated,
    ensure_data_plane,
    evidence_response,
    guard_capability,
    invocation_purpose,
    issue_context_receipt,
    paginate,
    resource_projection,
    rule_only,
    service_discovery_rows,
    service_steps_allowed,
    validate_references,
    validate_request_body,
    validate_service_arguments,
    validate_execution_context_receipt,
    validate_correlation_binding,
    validate_principal_context,
    require_application_principal,
    service_correlation_request_id,
)

# Re-export for tests
__all__ = ["app", "rule_only", "FGAuthorization"]


def _validate_startup_config() -> None:
    token = os.getenv("COGNARA_SERVICE_TOKEN", "")
    if not token or token != token.strip():
        raise RuntimeError(
            "COGNARA_SERVICE_TOKEN must be nonempty without surrounding whitespace"
        )
    callback = os.getenv("DE_FG_URL", "")
    parsed = urlsplit(callback)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "DE_FG_URL must be an HTTP(S) base URL without userinfo, query or fragment"
        )
    downstream = os.getenv("DE_FG_DOWNSTREAM", "rules").strip().lower()
    if downstream not in ("rules", "integrated"):
        raise RuntimeError("DE_FG_DOWNSTREAM must be rules or integrated")
    asset_resolver.validate_config()
    for name in (
        "DE_STARTUP_BOOTSTRAP",
        "DE_FG_ASYNC_TASKS",
        "DE_FG_ASYNC_ABORT",
    ):
        try:
            boolean_env(name)
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
    try:
        d.d3.evidence_retain_days()
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    resolver.validate_config()


@asynccontextmanager
async def lifespan(app):
    _validate_startup_config()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    from .fg_async_recovery import async_runtime
    from .fg_async_tasks import recommended_poll_interval_ms
    from .fg_events import recover_pending_completion_events
    from .fg_sync_runtime import service_runtime
    from .fg_event_worker import event_delivery_interval, event_delivery_runtime

    interval = event_delivery_interval()
    event_delivery_batch_size()  # Validate before starting components or workers.
    recommended_poll_interval_ms()  # Invalid config fails before startup.
    bootstrap = startup_bootstrap_enabled()
    if not bootstrap and store.database_status() != "AVAILABLE":
        raise RuntimeError(
            "Platform schema is not initialized; run `python -m app.init_db` explicitly"
        )
    with service_runtime(), async_runtime():
        if bootstrap:
            store.init()
            ensure_data_plane()
        try:
            recover_pending_completion_events()
        except (OSError, ValueError):
            # Preserve a damaged completion cache for operator inspection. Async
            # task reconciliation below fails closed instead of proving success.
            logging.getLogger(__name__).warning(
                "Completion event recovery is unavailable; cache remains preserved"
            )
        with event_delivery_runtime(interval):
            yield


app = FastAPI(title="OntoExec F/G integration", lifespan=lifespan)
MAX_FG_CALLBACK_BYTES = 64 * 1024
FG_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_FORMAL_ERROR_CODES = {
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
_RETRYABLE_ERROR_CODES = {
    "EXECUTION_ERROR",
    "RESOURCE_LIMIT_EXCEEDED",
    "EXECUTION_TIMEOUT",
    "INTERNAL_ERROR",
}


def _request_id(request: Request) -> str:
    supplied = request.headers.get("x-request-id", "")
    if FG_REQUEST_ID_PATTERN.fullmatch(supplied):
        return supplied
    return "request_" + uuid.uuid4().hex


def _require_request_id(request: Request) -> None:
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")


@app.middleware("http")
async def request_id_response_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Request-ID"] = response.headers.get(
        "X-Request-ID"
    ) or _request_id(request)
    return response


def _require_service_identity(request: Request) -> None:
    token = os.getenv("COGNARA_SERVICE_TOKEN", "")
    if not token or not hmac.compare_digest(
        request.headers.get("authorization", ""),
        "Bearer " + token,
    ):
        raise DeError("AUTHENTICATION_REQUIRED", "Invalid service credential")


@app.exception_handler(DeError)
async def error_handler(request, exc):
    request_id = _request_id(request)
    return JSONResponse(
        status_code=_error_status(exc.code),
        content={"request_id": request_id, "error": exc.to_dict()},
        headers={"X-Request-ID": request_id},
    )


def _error_status(code: str) -> int:
    return {
        "AUTHENTICATION_REQUIRED": 401,
        "AUTHORIZATION_DENIED": 403,
        "INVALID_REQUEST": 400,
        "VERSION_INCOMPATIBLE": 409,
        "ASSET_UNAVAILABLE": 404,
        "CAPABILITY_UNAVAILABLE": 503,
        "IDEMPOTENCY_CONFLICT": 409,
        "RESOURCE_LIMIT_EXCEEDED": 429,
        "EXECUTION_ERROR": 502,
        "EXECUTION_TIMEOUT": 504,
        "INTERNAL_ERROR": 500,
        "REFERENCE_NOT_READY": 409,
        "CANCELLATION_NOT_SUPPORTED": 409,
    }.get(code, 502)


def _contract_error_response(request: Request, exc: DeError) -> JSONResponse:
    return _fixed_error_response(
        request,
        exc.code,
        exc.message,
        exc.retryable,
        _error_status(exc.code),
    )


def _fixed_error_response(
    request: Request,
    code: str,
    message: str,
    retryable: bool,
    status: int,
) -> JSONResponse:
    request_id = _request_id(request)
    return JSONResponse(
        status_code=status,
        content={
            "request_id": request_id,
            "error": {
                "code": code,
                "message": message[:512],
                "retryable": retryable,
            },
        },
        headers={"X-Request-ID": request_id},
    )


def _unexpected_error_response(request: Request) -> JSONResponse:
    return _fixed_error_response(
        request,
        "INTERNAL_ERROR",
        "执行服务发生未预期异常",
        True,
        500,
    )


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request, exc):
    del exc
    return _fixed_error_response(
        request,
        "INVALID_REQUEST",
        "Request validation failed",
        False,
        400,
    )


class FGAuthorization:
    def __init__(self, request: Request):
        token = os.getenv("COGNARA_SERVICE_TOKEN", "")
        if not token or not hmac.compare_digest(
            request.headers.get("authorization", ""), "Bearer " + token
        ):
            raise DeError("AUTHENTICATION_REQUIRED", "Invalid service credential")
        self.headers = {
            "Authorization": "Bearer " + token,
            "X-Delegation-Token": request.headers.get("x-delegation-token", ""),
            "X-Request-ID": _request_id(request),
        }
        header_purpose = request.headers.get("x-invocation-purpose", "")
        if not header_purpose:
            raise DeError("AUTHENTICATION_REQUIRED", "Invalid invocation purpose")
        expected = invocation_purpose(request.url.path, header_purpose)
        if header_purpose != expected:
            raise DeError("AUTHENTICATION_REQUIRED", "Invalid invocation purpose")
        flush_event_outbox(self.headers)
        identity = self.callback(
            "identity/introspect",
            {"audience": "cognitive-business", "purpose": header_purpose},
        )
        self.principal = identity.get("principal_context") or {}
        validate_principal_context(self.principal)
        if (
            identity.get("active") is not True
            or not self.principal.get("actor_user_id")
            or not self.principal.get("tenant_id")
        ):
            raise DeError("AUTHENTICATION_REQUIRED", "Invalid delegation")

    def callback(self, path, body):
        base = os.getenv("DE_FG_URL", "").rstrip("/")
        if not base:
            raise DeError("CAPABILITY_UNAVAILABLE", "F/G callback URL is missing")
        try:
            response = httpx.post(
                base + "/internal/v1/" + path,
                json=body,
                headers=self.headers,
                timeout=5,
            )
            response.raise_for_status()
            content = getattr(response, "content", None)
            if content is not None and len(content) > MAX_FG_CALLBACK_BYTES:
                raise DeError(
                    "AUTHORIZATION_DENIED",
                    "F/G callback response is too large",
                )
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError("Invalid callback result")
            return result
        except httpx.TimeoutException as err:
            raise DeError(
                "EXECUTION_TIMEOUT",
                "F/G callback timed out; execution state is unknown",
            ) from err
        except (httpx.HTTPError, ValueError) as err:
            raise DeError("AUTHORIZATION_DENIED", "F/G callback failed; access denied") from err

    def check(self, kind, resource_id, action):
        result = self.callback(
            "authorization/check",
            {
                "resource": {"type": kind, "id": resource_id},
                "action": action,
                "context": {"entrypoint": "APPLICATION_RUNTIME"},
            },
        )
        if result.get("decision") != "ALLOW":
            raise DeError("AUTHORIZATION_DENIED", "F/G denied resource access")
        return result

    def decide(self, principal, resource, action, context):
        del principal, action, context
        result = self.check("ASSET", resource["id"], "execution.invoke")
        return {
            "decision": "ALLOW",
            "policy_id": result.get("policy_revision"),
            "obligations": [],
        }

    def native_principal(self):
        return {
            "user_id": self.principal["actor_user_id"],
            "tenant_id": self.principal["tenant_id"],
            "application_id": self.principal.get("application_id", ""),
            "client_type": "AGENT",
        }


_HEALTH_STORES = {
    "completion_cache": "completion_cache_status",
    "completion_event_recovery": None,
    "sync_journal": "sync_journal_store_status",
    "cancel_request": "cancel_request_store_status",
    "cancel_intent": "cancel_intent_store_status",
    "abort_signal": "abort_signal_store_status",
    "context_receipt": "context_receipt_store_status",
    "platform_database": "platform_database_status",
    "scenario_database": "scenario_database_status",
}


def _health_prometheus(body: dict) -> str:
    lines = [
        "# HELP cognara_de_health_up D/E aggregate health is UP",
        "# TYPE cognara_de_health_up gauge",
        f"cognara_de_health_up {1 if body.get('status') == 'UP' else 0}",
    ]
    for name in (
        "outbox_total",
        "outbox_pending",
        "outbox_retry_ready",
        "outbox_retry_waiting",
        "outbox_exhausted",
        "outbox_oldest_pending_age_seconds",
        "outbox_pending_age_unknown",
    ):
        value = body.get(name)
        if type(value) is int and value >= 0:
            lines.extend([
                f"# HELP cognara_de_{name} D/E {name.replace('_', ' ')}",
                f"# TYPE cognara_de_{name} gauge",
                f"cognara_de_{name} {value}",
            ])
    pending = body.get("outbox_pending_audit_outcomes")
    exhausted = body.get("outbox_exhausted_audit_outcomes")
    for outcome in ("success", "accepted", "denied", "failed", "partial", "canceled"):
        for prefix, counts in (
            ("pending", pending),
            ("exhausted", exhausted),
        ):
            value = counts.get(outcome) if isinstance(counts, dict) else None
            if type(value) is int and value >= 0:
                lines.append(
                    f'cognara_de_outbox_audit_{prefix}{{outcome="{outcome}"}} {value}'
                )
    recovery = body.get("completion_event_recovery_pending")
    if type(recovery) is int and recovery >= 0:
        lines.extend([
            "# HELP cognara_de_completion_event_recovery_pending Completion event batches waiting to enqueue",
            "# TYPE cognara_de_completion_event_recovery_pending gauge",
            f"cognara_de_completion_event_recovery_pending {recovery}",
        ])
    lines.extend([
        "# HELP cognara_de_store_up Fixed D/E critical-store availability",
        "# TYPE cognara_de_store_up gauge",
    ])
    for label, field in _HEALTH_STORES.items():
        if field is None:
            value = recovery == 0 if type(recovery) is int else 0
        else:
            value = 1 if body.get(field) in ("AVAILABLE", "NOT_REQUIRED", "DISABLED") else 0
        lines.append(f'cognara_de_store_up{{store="{label}"}} {value}')
    return "\n".join(lines) + "\n"


@app.get("/healthz")
def health(request: Request):
    from .fg_abort_signal import abort_store_status, async_abort_enabled
    from .fg_async_tasks import async_task_store_status, async_tasks_enabled
    from .fg_cancel import cancel_store_status
    from .fg_cancel_intent import intent_store_status
    from .fg_context_receipt import receipt_store_status
    from .fg_idempotency import (
        completion_recovery_pending_count,
        completion_store_status,
    )
    from .fg_in_flight import journal_store_status

    try:
        outbox = outbox_delivery_snapshot()
    except (OSError, ValueError):
        # Unknown counts must not masquerade as an empty/delivered queue.
        unavailable = {
            "status": "DEGRADED", "outbox_delivery_status": "UNAVAILABLE",
        }
        if request.query_params.get("format") == "prometheus":
            return PlainTextResponse(
                _health_prometheus(unavailable),
                status_code=503,
                media_type="text/plain; version=0.0.4; charset=utf-8",
            )
        return JSONResponse(status_code=503, content=unavailable)
    task_store_status = async_task_store_status()
    completion_status = completion_store_status()
    completion_recovery_pending = completion_recovery_pending_count()
    journal_status = journal_store_status()
    cancel_status = cancel_store_status()
    cancel_intent_status = intent_store_status()
    abort_status = (
        abort_store_status()
        if async_abort_enabled()
        else "DISABLED"
    )
    context_receipt_status = receipt_store_status()
    database_status = store.database_status()
    scenario_database_status = (
        scenario.database_status()
        if downstream_integrated()
        else "NOT_REQUIRED"
    )
    degraded = "UNAVAILABLE" in (
        task_store_status,
        completion_status,
        journal_status,
        cancel_status,
        cancel_intent_status,
        abort_status,
        context_receipt_status,
        database_status,
        scenario_database_status,
    )
    mode = "integrated" if downstream_integrated() else "rules-only"
    compat_mode = (
        getattr(request.app.state, "api_contract_mode", "") == "compat"
    )
    body = {
        "status": "DEGRADED" if degraded else "UP",
        "mode": "fg-de-compat" if compat_mode else "fg-de-only",
        "contract_surfaces": (
            ["PUBLIC_DE_G_V1", "FG_INTERNAL_V1"]
            if compat_mode
            else ["FG_INTERNAL_V1"]
        ),
        "mock": False,
        "downstream_data": "INTEGRATED" if downstream_integrated() else "RULES_ONLY",
        "fg_downstream": mode,
        "adapters": {
            "c2": os.getenv("DE_C2_MODE", "mock"),
            "g1": "fg-callback",
            "g1_url_configured": bool(os.getenv("DE_FG_URL", "")),
        },
        **outbox,
        "async_tasks_enabled": async_tasks_enabled(),
        "async_task_store_status": task_store_status,
        "completion_cache_status": completion_status,
        "completion_event_recovery_pending": completion_recovery_pending,
        "sync_journal_store_status": journal_status,
        "cancel_request_store_status": cancel_status,
        "cancel_intent_store_status": cancel_intent_status,
        "abort_signal_store_status": abort_status,
        "context_receipt_store_status": context_receipt_status,
        "platform_database_status": database_status,
        "scenario_database_status": scenario_database_status,
    }
    if request.query_params.get("format") == "prometheus":
        return PlainTextResponse(
            _health_prometheus(body),
            status_code=503 if degraded else 200,
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
    if degraded:
        return JSONResponse(status_code=503, content=body)
    return body


def _operations_status_request(request: Request):
    from .fg_abort_signal import abort_store_status, async_abort_enabled
    from .fg_context_receipt import receipt_store_status
    from .fg_cancel import cancel_store_status
    from .fg_cancel_intent import intent_store_status
    from .fg_async_tasks import async_task_store_status, async_tasks_enabled
    from .fg_idempotency import (
        completion_recovery_pending_count,
        completion_store_status,
    )
    from .fg_in_flight import journal_store_status

    _require_service_identity(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    try:
        outbox_status = outbox_delivery_snapshot().get(
            "outbox_delivery_status",
            "UNAVAILABLE",
        )
    except (OSError, ValueError):
        outbox_status = "UNAVAILABLE"
    return build_operations_status(
        platform_database_status=store.database_status(),
        scenario_database_status=(
            scenario.database_status()
            if downstream_integrated()
            else "NOT_REQUIRED"
        ),
        context_receipt_status=receipt_store_status(),
        completion_cache_status=completion_store_status(),
        completion_recovery_pending=completion_recovery_pending_count(),
        sync_journal_status=journal_store_status(),
        outbox_delivery_status=outbox_status,
        cancel_request_status=cancel_store_status(),
        cancel_intent_status=intent_store_status(),
        async_tasks_enabled=async_tasks_enabled(),
        async_task_status=async_task_store_status(),
        async_abort_enabled=async_abort_enabled(),
        abort_signal_status=abort_store_status(),
        integrated=downstream_integrated(),
    )


@app.get("/internal/v1/operations/status")
def operations_status(request: Request):
    try:
        return _operations_status_request(request)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _assets_discover_request(request: Request, body: dict | None):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    validate_request_body(DISCOVER_ASSETS_REQUEST, body, "DiscoverAssetsRequest")
    assert body is not None
    # The built-in validation catalog contains only supply-chain assets.
    if body.get("domain_ref") not in (None, "", "supply"):
        return paginate([], body)
    query = (body.get("query") or "").strip().lower()
    types = set(body.get("asset_types") or [])
    rows = []
    for item in FG_ASSET_CATALOG:
        if query and not any(query in item[field].lower() for field in ("asset_id", "name", "summary")):
            continue
        if types and item["asset_type"] not in types:
            continue
        try:
            auth.check("ASSET", item["asset_id"], "asset.discover")
        except DeError:
            continue
        rows.append(dict(item))
    return paginate(rows, body)


@app.post("/internal/v1/assets/discover")
def assets_discover(request: Request, body: dict | None = Body(default=None)):
    try:
        return _assets_discover_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _assets_context_request(request: Request, body: dict):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    if not ASSET_CONTEXT_REQUEST.is_valid(body):
        raise DeError("INVALID_REQUEST", "Request does not match AssetContextRequest")
    refs, level = body["asset_refs"], body["level"]
    items = []
    versions: dict[str, str] = {}
    a4 = asset_resolver.configured()
    for ref in refs:
        asset_id = ref["asset_id"]
        auth.check("ASSET", str(asset_id), "asset.context.read")
        try:
            if a4 is not None and asset_resolver.ASSET_ID.fullmatch(str(asset_id)):
                item, resolved_version = a4.context(auth, str(asset_id), level)
                items.append(item)
            else:
                item = asset_context_items(str(asset_id), level)
                items.append(item)
                resolved_version = item["resolved_version"]
        except DeError:
            raise
        except Exception as err:
            raise DeError("ASSET_UNAVAILABLE", "Asset not in F/G catalog") from err
        versions[str(asset_id)] = resolved_version
    receipt = issue_context_receipt(auth.principal, versions, level)
    return {"items": items, "context_receipt": receipt}


@app.post("/internal/v1/assets/context")
def assets_context(request: Request, body: dict = Body(...)):
    try:
        return _assets_context_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _references_validate_request(request: Request, body: dict):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    validate_request_body(
        REFERENCE_VALIDATION_REQUEST,
        body,
        "ReferenceValidationRequest",
    )
    return validate_references(
        auth,
        body.get("references") or [],
        body.get("draft_revision") or "",
        body.get("purpose") or "",
        resolver=asset_resolver.configured(),
    )


@app.post("/internal/v1/references/validate")
def references_validate(request: Request, body: dict = Body(...)):
    try:
        return _references_validate_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _resource_content_projection_request(request: Request, resource_id: str):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    if not 1 <= len(resource_id) <= 128:
        raise DeError("INVALID_REQUEST", "Resource ID must be 1-128 characters")
    auth.check("ASSET", resource_id, "asset.context.read")
    return resource_projection(resource_id)


@app.get("/internal/v1/resources/{id}/content-projection")
def resource_content_projection(request: Request, id: str):
    try:
        return _resource_content_projection_request(request, id)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _services_discover_request(request: Request, body: dict | None):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    validate_request_body(DISCOVER_SERVICES_REQUEST, body, "DiscoverServicesRequest")
    assert body is not None
    channel = body["channel"]
    if channel != "INTERNAL_APPLICATION":
        raise DeError("INVALID_REQUEST", "只允许内部应用渠道")
    query = (body.get("query") or "").strip()
    items = service_discovery_rows(auth, channel, query)
    return paginate(items, body)


@app.post("/internal/v1/services/discover")
def services(request: Request, body: dict | None = Body(default=None)):
    try:
        return _services_discover_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _execute_request(request: Request, body: dict):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    require_application_principal(auth.principal)
    validate_request_body(
        EXECUTION_REQUEST_COMPAT,
        body,
        "ExecutionRequest compatibility profile",
    )
    payload = body["payload"]
    guard_capability(body["capability_type"], payload)
    target = body.get("target") or body.get("asset_ref") or {}
    key = request.headers.get("idempotency-key", "")
    if not key or not target.get("asset_id"):
        raise DeError("INVALID_REQUEST", "Idempotency-Key and target.asset_id are required")
    service_correlation_request_id(key)
    binding = [
        auth.principal.get(k, "")
        for k in (
            "tenant_id",
            "actor_user_id",
            "application_id",
            "application_release_id",
            "turn_id",
        )
    ]
    task_id = "fg_" + hashlib.sha256(json.dumps([binding, key]).encode()).hexdigest()[:60]
    execution_options = dict(body.get("execution_options") or {})
    if "max_rows" in execution_options:
        if "limit" in execution_options:
            raise DeError(
                "INVALID_REQUEST",
                "execution_options cannot contain both max_rows and limit",
            )
        execution_options["limit"] = execution_options.pop("max_rows")
    env = {
        "task_id": task_id,
        "capability_type": body["capability_type"],
        "target": target,
        "payload": payload,
        "principal_context": auth.native_principal(),
        "correlation_context": {"request_id": task_id},
        "execution_options": execution_options,
    }
    current = authorization.set(auth)
    try:
        auth.check("ASSET", target["asset_id"], "execution.invoke")
        validate_correlation_binding(
            auth.principal,
            body.get("correlation_context"),
        )
        actions = ["execution.invoke"]
        if body["capability_type"] == "BASIC_METRIC":
            auth.check("ASSET", target["asset_id"], "asset.context.read")
            actions.append("asset.context.read")
            if target["asset_id"] == "chip-gap-metric":
                raise DeError("CAPABILITY_UNAVAILABLE", "F/G metric execution contract is not connected")
            validate_execution_context_receipt(
                auth.principal,
                target,
                body.get("preconditions"),
            )
        previous = store.get_task(task_id)
        if previous and loads_json(previous["envelope"]) != env:
            raise DeError("VERSION_INCOMPATIBLE", "Idempotency key reused with different input")
        body_digest = request_digest(body)
        owner = owner_key(auth.principal)
        cached = get_completed(owner, "DIRECT_EXECUTION", key, body_digest)
        if cached:
            return JSONResponse(
                status_code=200,
                content=project_direct_execution(cached["result"]),
            )
        if digest_conflict(owner, "DIRECT_EXECUTION", key, body_digest):
            raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
        from .fg_in_flight import direct_execution_in_flight

        resource = {"type": "ASSET", "id": target["asset_id"], "actions": actions}
        with direct_execution_in_flight(direct_request_id_for(auth.principal, key),
                                        principal=auth.principal, resource=resource) as confirm_completed:
            # A different request may have completed after the initial cache read.
            cached = get_completed(owner, "DIRECT_EXECUTION", key, body_digest)
            if cached:
                confirm_completed()
                return JSONResponse(
                    status_code=200,
                    content=project_direct_execution(cached["result"]),
                )
            if digest_conflict(owner, "DIRECT_EXECUTION", key, body_digest):
                raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
            result, status = d.handle(env)
            if status == 200 and isinstance(result, dict):
                response_result = project_direct_execution(result)
                audit, usage = direct_completion_events(
                    auth.principal,
                    target["asset_id"],
                    response_result["execution_id"],
                    status=response_result["status"],
                )
                staged_events = [
                    {"kind": "audit-events", "event": audit},
                    {"kind": "usage-events", "event": usage},
                ]
                save_completed(
                    owner, "DIRECT_EXECUTION", key, body_digest, response_result,
                    execution_id=response_result["execution_id"],
                    principal=auth.principal, resource=resource,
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
                            "DIRECT_EXECUTION",
                            key,
                            body_digest,
                        )
                    except (OSError, ValueError):
                        # The pair remains attached to the completed row and is
                        # recovered by startup or the existing outbox worker.
                        pass
                confirm_completed()
                return JSONResponse(status_code=status, content=response_result)
            source_error = result.get("error") if isinstance(result, dict) else None
            source_error = source_error if isinstance(source_error, dict) else {}
            code = source_error.get("code")
            if code not in _FORMAL_ERROR_CODES:
                code = "INTERNAL_ERROR"
            message = source_error.get("message")
            if not isinstance(message, str) or not message:
                message = "直接执行失败"
            retryable = source_error.get("retryable")
            if not isinstance(retryable, bool):
                retryable = code in _RETRYABLE_ERROR_CODES
            return _fixed_error_response(
                request,
                code,
                message,
                retryable,
                status if 400 <= status <= 599 else 502,
            )
    finally:
        authorization.reset(current)


@app.post("/internal/v1/executions")
def execute(request: Request, body: dict = Body(...)):
    try:
        return _execute_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _execution_lookup_request(request: Request, body: dict):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    validate_request_body(
        EXECUTION_LOOKUP_REQUEST,
        body,
        "ExecutionLookupRequest",
    )
    operation = body.get("operation") or ""
    idem_key = body.get("idempotency_key") or ""
    digest = body.get("request_digest") or ""
    if (
        operation not in ("DIRECT_EXECUTION", "SERVICE_EXECUTION")
        or not isinstance(idem_key, str)
        or not 1 <= len(idem_key) <= 256
        or not isinstance(digest, str)
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
    ):
        raise DeError("INVALID_REQUEST", "恢复参数无效")
    from .fg_cancel_intent import enrich_lookup

    if "async_task_id" in body:
        if operation != "SERVICE_EXECUTION":
            raise DeError("INVALID_REQUEST", "异步任务仅用于服务执行恢复")
        from .fg_async_tasks import authorized_task

        authorized_task(auth, body["async_task_id"])
        # Resolve this authorized task only; do not combine it with a different
        # cached request/result or caller-supplied execution-ID hints.
        return enrich_lookup(operation, {
            "operation": operation, "state": "UNKNOWN", "safe_to_resubmit_same_key": False,
        }, {"async_task_id": body["async_task_id"]})

    from .fg_recovery import recover_completed

    return recover_completed(auth, operation, idem_key, digest)


@app.post("/internal/v1/execution-requests/lookup")
def execution_lookup(request: Request, body: dict = Body(...)):
    try:
        return _execution_lookup_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _invoke_service_request(request: Request, body: dict):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    idem = request.headers.get("idempotency-key", "")
    if not idem:
        raise DeError("INVALID_REQUEST", "Idempotency-Key is required")
    validate_request_body(
        SERVICE_EXECUTION_REQUEST, body, "ServiceExecutionRequest"
    )
    from .fg_service_invoke import execute_service_execution

    return execute_service_execution(auth, idem, body)


@app.post("/internal/v1/service-executions")
def invoke(request: Request, body: dict = Body(...)):
    try:
        return _invoke_service_request(request, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _get_service_request(request: Request, service_execution_id: str):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    if not 1 <= len(service_execution_id) <= 128:
        raise DeError("INVALID_REQUEST", "Invalid service execution ID")

    from .fg_idempotency import execution_record_by_id
    from .fg_recovery import authorize_execution_record
    from .fg_service_lookup import project_service_execution

    row = execution_record_by_id(service_execution_id)
    if (
        row is None
        or row.get("operation") != "SERVICE_EXECUTION"
        or row.get("service_execution_id") != service_execution_id
    ):
        raise DeError("ASSET_UNAVAILABLE", "服务执行记录不可用")
    authorize_execution_record(auth, row)
    return project_service_execution(row)


@app.get("/internal/v1/service-executions/{service_execution_id}")
def get_service_execution(request: Request, service_execution_id: str):
    try:
        return _get_service_request(request, service_execution_id)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


@app.post("/internal/v1/async-tasks")
def async_task_submit(request: Request, body: dict = Body(...)):
    try:
        auth = FGAuthorization(request)
        _require_request_id(request)
        idem = request.headers.get("idempotency-key", "")
        if not idem:
            raise DeError("INVALID_REQUEST", "Idempotency-Key is required")
        from .fg_async_tasks import submit_service_task

        return submit_service_task(auth, idem, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


@app.get("/internal/v1/async-tasks/{task_id}")
def async_task_poll(request: Request, task_id: str):
    try:
        auth = FGAuthorization(request)
        _require_request_id(request)
        from .fg_async_tasks import authorized_task, public_task_view

        row = authorized_task(auth, task_id)
        return public_task_view(row)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


@app.post("/internal/v1/async-tasks/{task_id}/cancel")
def async_task_cancel(request: Request, task_id: str):
    try:
        auth = FGAuthorization(request)
        _require_request_id(request)
        from .fg_async_tasks import authorized_task, cancel_task

        authorized_task(auth, task_id)
        return cancel_task(task_id)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _execution_evidence_request(request: Request, execution_id: str):
    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    auth.check("EXECUTION", execution_id, "evidence.read")
    return evidence_response(execution_id, auth.principal)


def _execution_evidence_graph_request(request: Request, execution_id: str):
    from . import graph_export

    auth = FGAuthorization(request)
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    auth.check("EXECUTION", execution_id, "evidence.read")
    evidence = store.get_evidence_by_execution(execution_id)
    if not evidence:
        raise DeError("ASSET_UNAVAILABLE", "Evidence not available")
    projection = evidence_response(execution_id, auth.principal)
    graph = graph_export.export([evidence.get("evidence_id")])
    return {
        "contract_revision": "de.evidence-graph.v1",
        "execution_id": execution_id,
        "evidence_refs": projection.get("evidence_refs") or graph.get("refs") or [],
        "graph": graph,
        "read_only": True,
    }


@app.get("/internal/v1/executions/{execution_id}/evidence")
def execution_evidence(request: Request, execution_id: str):
    try:
        return _execution_evidence_request(request, execution_id)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


@app.get("/internal/v1/executions/{execution_id}/evidence/graph")
def execution_evidence_graph(request: Request, execution_id: str):
    try:
        return _execution_evidence_graph_request(request, execution_id)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


_CANCEL_STATUS_MAP = {
    "ACCEPTED": "ACCEPTED",
    "CANCEL_RECEIVED": "ACCEPTED",
    "CANCEL_ACCEPTED": "ACCEPTED",
    "CANCELED": "CANCELED",
    "NO_OP_ALREADY_COMPLETED": "ALREADY_TERMINAL",
    "ALREADY_TERMINAL": "ALREADY_TERMINAL",
    "NOT_SUPPORTED": "NOT_SUPPORTED",
}


def _project_cancel_response(body: dict) -> dict:
    status = _CANCEL_STATUS_MAP.get(body.get("status"))
    if status is None:
        raise DeError("INTERNAL_ERROR", "取消响应状态无效")
    projected = {}
    for key in ("cancel_request_id", "target_id"):
        value = body.get(key)
        if not isinstance(value, str) or not 1 <= len(value) <= 128:
            raise DeError("INTERNAL_ERROR", "取消响应关联标识无效")
        projected[key] = value
    message = body.get("message")
    if isinstance(message, str) and 1 <= len(message) <= 512:
        projected["message"] = message
    projected["status"] = status
    return projected


def _cancel_response(
    target_id: str, running: bool, abort_target: str
) -> tuple[dict, bool]:
    base = {
        "cancel_request_id": "cancel_" + uuid.uuid4().hex,
        "target_id": target_id,
    }
    if running:
        from .fg_abort_signal import async_abort_enabled, request_abort

        if async_abort_enabled():
            request_abort(abort_target)
            return ({
                **base,
                "status": "ACCEPTED",
                "message": "已向下游发出协作式中止信号；进行中任务应尽快退出",
            }, False)
        return (
            {
                **base,
                "status": "ACCEPTED",
                "message": "已记录取消意图；同步验证路径无法中断进行中的计算",
            },
            True,
        )
    return (
        {
            **base,
            "status": "ALREADY_TERMINAL",
            "message": "执行已完成，取消为无操作；不能声称已经中止进行中的远端任务",
        },
        False,
    )


def _cancel_handler(
    request: Request,
    auth,
    target_id: str,
    operation: str,
    body: dict | None,
) -> dict:
    request_id = request.headers.get("x-request-id", "")
    if not FG_REQUEST_ID_PATTERN.fullmatch(request_id):
        raise DeError("INVALID_REQUEST", "X-Request-ID is required")
    validate_request_body(CANCEL_REQUEST, body, "CancelRequest")
    idem = request.headers.get("idempotency-key", "")
    if idem:
        service_correlation_request_id(idem)
    from .fg_cancel import cancel_replay_key, operation_lock, record, replay
    from .fg_idempotency import execution_record_by_id
    from .fg_in_flight import record_by_id
    from .fg_recovery import authorize_execution_record

    row = execution_record_by_id(target_id)
    running = row is None
    if row is not None:
        field = "service_execution_id" if operation == "SERVICE_EXECUTION" else "execution_id"
        if row.get(field) != target_id:
            raise DeError("ASSET_UNAVAILABLE", "执行记录不可用")
    else:
        row = record_by_id(target_id)
        kind = "SERVICE_EXECUTION" if operation == "SERVICE_EXECUTION" else "EXECUTION"
        if row is None or row.get("kind") != kind:
            raise DeError("ASSET_UNAVAILABLE", "执行记录不可用")
    authorize_execution_record(auth, row)
    if running and row.get("state", "RUNNING") != "RUNNING":
        raise DeError("VERSION_INCOMPATIBLE", "原执行进程已中断或结果未知，无法确认取消",
                      detail={"recovery_required": True, "safe_to_resubmit_same_key": False})
    # Authorization precedes replay: a cached cancellation is never a grant.
    scoped_key = cancel_replay_key(auth.principal, operation, idem) if idem else ""
    lock_key = scoped_key or f"{operation}:{target_id}"
    with operation_lock(lock_key):
        if scoped_key:
            cached = replay(scoped_key)
            if cached:
                if cached.get("target_id") != target_id:
                    raise DeError("IDEMPOTENCY_CONFLICT", "取消幂等键已绑定其他执行")
                return _project_cancel_response(cached)
        from .fg_cancel_intent import record_intent

        response, record_cancel_intent = _cancel_response(
            target_id,
            running,
            row.get("service_execution_id") or target_id,
        )
        if record_cancel_intent:
            record_intent(target_id)
        if scoped_key:
            response = record(scoped_key, response)
        return response


def _execution_cancel_request(
    request: Request,
    execution_id: str,
    body: dict | None,
):
    auth = FGAuthorization(request)
    return _cancel_handler(
        request,
        auth,
        execution_id,
        "DIRECT_EXECUTION",
        body,
    )


@app.post("/internal/v1/executions/{execution_id}/cancel")
def execution_cancel(
    request: Request,
    execution_id: str,
    body: dict | None = Body(default=None),
):
    try:
        return _execution_cancel_request(request, execution_id, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)


def _service_execution_cancel_request(
    request: Request,
    execution_id: str,
    body: dict | None,
):
    auth = FGAuthorization(request)
    return _cancel_handler(
        request,
        auth,
        execution_id,
        "SERVICE_EXECUTION",
        body,
    )


@app.post("/internal/v1/service-executions/{execution_id}/cancel")
def service_execution_cancel(
    request: Request,
    execution_id: str,
    body: dict | None = Body(default=None),
):
    try:
        return _service_execution_cancel_request(request, execution_id, body)
    except DeError as exc:
        return _contract_error_response(request, exc)
    except Exception:
        return _unexpected_error_response(request)
