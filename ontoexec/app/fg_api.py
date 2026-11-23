"""F/G-only entry point. No mock routes, demo data bootstrap or C2 fallback.

Run uvicorn app.fg_api:app from ontoexec. Default DE_FG_DOWNSTREAM=rules keeps pure-input rules only.
Set DE_FG_DOWNSTREAM=integrated to enable full D capabilities (A/B/C bootstrap, HTTP adapters).
"""
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import os
import uuid

import httpx
from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse

from . import d, e, store
from .config import DATA_DIR
from .errors import DeError
from .fg_context import authorization
from .fg_events import deliver_service_completion_events, flush_event_outbox, outbox_pending_count
from .fg_idempotency import (
    digest_conflict,
    get_completed,
    lookup as idempotency_lookup,
    owner_key,
    request_digest,
    save_completed,
)
from .fg_support import (
    FG_ASSET_CATALOG,
    asset_context_items,
    downstream_integrated,
    ensure_data_plane,
    evidence_response,
    guard_capability,
    invocation_purpose,
    issue_context_receipt,
    paginate,
    rule_only,
    service_discovery_rows,
    service_steps_allowed,
    validate_references,
    validate_service_arguments,
    service_correlation_request_id,
)

# Re-export for tests
__all__ = ["app", "rule_only", "FGAuthorization"]


@asynccontextmanager
async def lifespan(app):
    if not os.getenv("COGNARA_SERVICE_TOKEN") or not os.getenv("DE_FG_URL"):
        raise RuntimeError("COGNARA_SERVICE_TOKEN and DE_FG_URL are required")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    store.init()
    ensure_data_plane()
    yield


app = FastAPI(title="OntoExec F/G integration", lifespan=lifespan)


@app.exception_handler(DeError)
async def error_handler(request, exc):
    codes = {
        "AUTHORIZATION_DENIED": 403,
        "INVALID_REQUEST": 400,
        "VERSION_INCOMPATIBLE": 409,
        "ASSET_UNAVAILABLE": 404,
        "CAPABILITY_UNAVAILABLE": 503,
        "IDEMPOTENCY_CONFLICT": 409,
    }
    return JSONResponse(
        status_code=codes.get(exc.code, 502), content={"error": exc.to_dict()}
    )


class FGAuthorization:
    def __init__(self, request: Request):
        token = os.getenv("COGNARA_SERVICE_TOKEN", "")
        if not token or not hmac.compare_digest(
            request.headers.get("authorization", ""), "Bearer " + token
        ):
            raise DeError("AUTHORIZATION_DENIED", "Invalid service credential")
        self.headers = {
            "Authorization": "Bearer " + token,
            "X-Delegation-Token": request.headers.get("x-delegation-token", ""),
        }
        header_purpose = request.headers.get("x-invocation-purpose", "")
        if not header_purpose:
            raise DeError("AUTHORIZATION_DENIED", "Invalid invocation purpose")
        expected = invocation_purpose(request.url.path, header_purpose)
        if header_purpose != expected:
            raise DeError("AUTHORIZATION_DENIED", "Invalid invocation purpose")
        flush_event_outbox(self.headers)
        identity = self.callback(
            "identity/introspect",
            {"audience": "cognitive-business", "purpose": header_purpose},
        )
        self.principal = identity.get("principal_context") or {}
        if (
            identity.get("active") is not True
            or not self.principal.get("actor_user_id")
            or not self.principal.get("tenant_id")
        ):
            raise DeError("AUTHORIZATION_DENIED", "Invalid delegation")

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
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError("Invalid callback result")
            return result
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
            "application_id": self.principal.get("application_id", ""),
            "client_type": "AGENT",
        }


@app.get("/healthz")
def health():
    mode = "integrated" if downstream_integrated() else "rules-only"
    return {
        "status": "UP",
        "mode": "fg-de-only",
        "mock": False,
        "downstream_data": "INTEGRATED" if downstream_integrated() else "RULES_ONLY",
        "fg_downstream": mode,
        "adapters": {
            "c2": os.getenv("DE_C2_MODE", "mock"),
            "g1": "fg-callback",
            "g1_url": os.getenv("DE_FG_URL", ""),
        },
        "outbox_pending": outbox_pending_count(),
    }


@app.post("/internal/v1/assets/discover")
def assets_discover(request: Request, body: dict = Body(default={})):
    auth = FGAuthorization(request)
    query = (body.get("query") or "").strip()
    types = set(body.get("asset_types") or [])
    rows = []
    for item in FG_ASSET_CATALOG:
        if query and query not in item["name"] and query not in item.get("summary", ""):
            continue
        if types and item["asset_type"] not in types:
            continue
        try:
            auth.check("ASSET", item["asset_id"], "asset.discover")
        except DeError:
            continue
        rows.append(dict(item))
    return paginate(rows, body)


@app.post("/internal/v1/assets/context")
def assets_context(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    refs = body.get("asset_refs") or []
    level = body.get("level") or "SUMMARY"
    if not refs or len(refs) > 20:
        raise DeError("INVALID_REQUEST", "asset_refs count must be between 1 and 20")
    if level not in ("SUMMARY", "STANDARD", "EXECUTION_CONTEXT"):
        raise DeError("INVALID_REQUEST", "Invalid context level")
    items = []
    versions: dict[str, str] = {}
    for ref in refs:
        asset_id = ref.get("asset_id") if isinstance(ref, dict) else ref
        if not asset_id:
            raise DeError("INVALID_REQUEST", "asset_id required")
        auth.check("ASSET", str(asset_id), "asset.context.read")
        try:
            items.append(asset_context_items(str(asset_id), level))
        except DeError:
            raise
        except Exception as err:
            raise DeError("ASSET_UNAVAILABLE", "Asset not in F/G catalog") from err
        versions[str(asset_id)] = "v1"
    receipt = issue_context_receipt(auth.principal, versions, level)
    return {"items": items, "context_receipt": receipt}


@app.post("/internal/v1/references/validate")
def references_validate(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    return validate_references(
        auth, body.get("references") or [], body.get("draft_revision") or "", body.get("purpose") or ""
    )


@app.post("/internal/v1/services/discover")
def services(request: Request, body: dict = Body(default={})):
    auth = FGAuthorization(request)
    channel = body.get("channel") or "INTERNAL_APPLICATION"
    if channel != "INTERNAL_APPLICATION":
        raise DeError("INVALID_REQUEST", "只允许内部应用渠道")
    query = (body.get("query") or "").strip()
    items = service_discovery_rows(auth, channel, query)
    return paginate(items, body)


@app.post("/internal/v1/executions")
def execute(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    payload = body.get("payload") or {}
    guard_capability(body.get("capability_type"), payload)
    target = body.get("target") or body.get("asset_ref") or {}
    key = request.headers.get("idempotency-key", "")
    if not key or not target.get("asset_id"):
        raise DeError("INVALID_REQUEST", "Idempotency-Key and target.asset_id are required")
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
    env = {
        "task_id": task_id,
        "capability_type": body["capability_type"],
        "target": target,
        "payload": payload,
        "principal_context": auth.native_principal(),
        "correlation_context": {"request_id": task_id},
        "execution_options": body.get("execution_options") or {},
    }
    current = authorization.set(auth)
    try:
        auth.check("ASSET", target["asset_id"], "execution.invoke")
        previous = store.get_task(task_id)
        if previous and json.loads(previous["envelope"]) != env:
            raise DeError("VERSION_INCOMPATIBLE", "Idempotency key reused with different input")
        body_digest = request_digest(body)
        owner = owner_key(auth.principal)
        cached = get_completed(owner, "DIRECT_EXECUTION", key, body_digest)
        if cached:
            return JSONResponse(status_code=200, content=cached["result"])
        if digest_conflict(owner, "DIRECT_EXECUTION", key, body_digest):
            raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
        result, status = d.handle(env)
        if status == 200 and isinstance(result, dict):
            save_completed(
                owner,
                "DIRECT_EXECUTION",
                key,
                body_digest,
                result,
                execution_id=str(result.get("execution_id") or ""),
            )
        return JSONResponse(status_code=status, content=result)
    finally:
        authorization.reset(current)


@app.post("/internal/v1/execution-requests/lookup")
def execution_lookup(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    operation = body.get("operation") or ""
    idem_key = body.get("idempotency_key") or ""
    digest = body.get("request_digest") or ""
    if operation not in ("DIRECT_EXECUTION", "SERVICE_EXECUTION") or not idem_key or not digest.startswith("sha256:"):
        raise DeError("INVALID_REQUEST", "恢复参数无效")
    owner = owner_key(auth.principal)
    from .fg_cancel_intent import enrich_lookup

    row = idempotency_lookup(owner, operation, idem_key, digest)
    if digest_conflict(owner, operation, idem_key, digest):
        raise DeError("IDEMPOTENCY_CONFLICT", "原请求摘要不一致")
    return enrich_lookup(operation, row, body)


@app.post("/internal/v1/service-executions")
def invoke(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    idem = request.headers.get("idempotency-key", "")
    if not idem:
        raise DeError("INVALID_REQUEST", "Idempotency-Key is required")
    body_digest = request_digest(body)
    owner = owner_key(auth.principal)
    cached = get_completed(owner, "SERVICE_EXECUTION", idem, body_digest)
    if cached:
        return cached["result"]
    if digest_conflict(owner, "SERVICE_EXECUTION", idem, body_digest):
        raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
    ref = body.get("service_ref") or {}
    service_id, version = ref.get("service_id"), ref.get("version")
    if not service_id or not version:
        raise DeError("INVALID_REQUEST", "An explicit service ID and version are required")
    auth.check("SERVICE", service_id, "service.invoke")
    service_execution_id = "svc_" + idem[:24]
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
    from .fg_in_flight import service_execution_in_flight
    from .fg_support import optional_validate_delay

    current = authorization.set(auth)
    execution_id = ""
    try:
        with service_execution_in_flight(service_execution_id):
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
                execution_id = ""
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
            )
            return payload
    finally:
        authorization.reset(current)


@app.get("/internal/v1/executions/{execution_id}/evidence")
def execution_evidence(request: Request, execution_id: str):
    auth = FGAuthorization(request)
    auth.check("EXECUTION", execution_id, "evidence.read")
    return evidence_response(execution_id, auth.principal)


def _cancel_response(target_id: str) -> dict:
    from .fg_idempotency import execution_record_by_id
    from .fg_in_flight import is_in_flight

    base = {
        "cancel_request_id": "cancel_" + uuid.uuid4().hex[:12],
        "target_id": target_id,
    }
    if is_in_flight(target_id):
        from .fg_abort_signal import async_abort_enabled, request_abort

        if async_abort_enabled():
            request_abort(target_id)
            return {
                **base,
                "status": "CANCEL_ACCEPTED",
                "downstream_abort_signaled": True,
                "message": "已向下游发出协作式中止信号；进行中任务应尽快退出",
            }
        return {
            **base,
            "status": "CANCEL_RECEIVED",
            "message": "已记录取消意图；同步验证路径无法中断进行中的计算",
        }
    row = execution_record_by_id(target_id)
    if row and row.get("result"):
        msg = "执行已完成，取消为无操作；不能声称已经中止进行中的远端任务"
        if row.get("service_execution_id") == target_id:
            msg = "服务执行已完成，取消为无操作"
        return {**base, "status": "NO_OP_ALREADY_COMPLETED", "message": msg}
    return {
        **base,
        "status": "NOT_SUPPORTED",
        "message": "当前验证执行为同步完成，不支持远端取消；不能声称已经中止",
    }


def _cancel_handler(request: Request, target_id: str) -> dict:
    from .fg_cancel import record, replay

    idem = request.headers.get("Idempotency-Key") or request.headers.get("idempotency-key") or ""
    if idem:
        cached = replay(idem)
        if cached:
            return cached
    from .fg_cancel_intent import record_intent

    body = _cancel_response(target_id)
    if body.get("status") == "CANCEL_RECEIVED":
        record_intent(target_id)
    if idem:
        body = record(idem, body)
    return body


@app.post("/internal/v1/executions/{execution_id}/cancel")
def execution_cancel(request: Request, execution_id: str):
    FGAuthorization(request)
    return _cancel_handler(request, execution_id)


@app.post("/internal/v1/service-executions/{execution_id}/cancel")
def service_execution_cancel(request: Request, execution_id: str):
    FGAuthorization(request)
    return _cancel_handler(request, execution_id)