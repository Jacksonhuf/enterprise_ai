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
from .fg_events import (
    deliver_service_completion_events,
    event_delivery_batch_size,
    flush_event_outbox,
    outbox_delivery_snapshot,
)
from .fg_idempotency import (
    digest_conflict,
    direct_request_id_for,
    get_completed,
    owner_key,
    request_digest,
    save_completed,
)
from .fg_support import (
    ASSET_CONTEXT_REQUEST,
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
    from .fg_async_recovery import async_runtime
    from .fg_sync_runtime import service_runtime
    from .fg_event_worker import event_delivery_interval, event_delivery_runtime

    interval = event_delivery_interval()
    event_delivery_batch_size()  # Validate before starting components or workers.
    with service_runtime(), async_runtime():
        store.init()
        ensure_data_plane()
        with event_delivery_runtime(interval):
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
    from .fg_async_tasks import async_tasks_enabled

    try:
        outbox = outbox_delivery_snapshot()
    except (OSError, ValueError):
        # Unknown counts must not masquerade as an empty/delivered queue.
        return JSONResponse(status_code=503, content={
            "status": "DEGRADED", "outbox_delivery_status": "UNAVAILABLE",
        })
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
        **outbox,
        "async_tasks_enabled": async_tasks_enabled(),
    }


@app.post("/internal/v1/assets/discover")
def assets_discover(request: Request, body: dict = Body(default={})):
    auth = FGAuthorization(request)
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


@app.post("/internal/v1/assets/context")
def assets_context(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    if not ASSET_CONTEXT_REQUEST.is_valid(body):
        raise DeError("INVALID_REQUEST", "Request does not match AssetContextRequest")
    refs, level = body["asset_refs"], body["level"]
    items = []
    versions: dict[str, str] = {}
    for ref in refs:
        asset_id = ref["asset_id"]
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
        actions = ["execution.invoke"]
        if body["capability_type"] == "BASIC_METRIC":
            auth.check("ASSET", target["asset_id"], "asset.context.read")
            actions.append("asset.context.read")
            if target["asset_id"] == "chip-gap-metric":
                raise DeError("CAPABILITY_UNAVAILABLE", "F/G metric execution contract is not connected")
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
        from .fg_in_flight import direct_execution_in_flight

        resource = {"type": "ASSET", "id": target["asset_id"], "actions": actions}
        with direct_execution_in_flight(direct_request_id_for(auth.principal, key),
                                        principal=auth.principal, resource=resource) as confirm_completed:
            # A different request may have completed after the initial cache read.
            cached = get_completed(owner, "DIRECT_EXECUTION", key, body_digest)
            if cached:
                confirm_completed()
                return JSONResponse(status_code=200, content=cached["result"])
            if digest_conflict(owner, "DIRECT_EXECUTION", key, body_digest):
                raise DeError("IDEMPOTENCY_CONFLICT", "同键载荷不同")
            result, status = d.handle(env)
            if status == 200 and isinstance(result, dict):
                save_completed(
                    owner, "DIRECT_EXECUTION", key, body_digest, result,
                    execution_id=str(result.get("execution_id") or ""),
                    principal=auth.principal, resource=resource,
                )
                confirm_completed()
            return JSONResponse(status_code=status, content=result)
    finally:
        authorization.reset(current)


@app.post("/internal/v1/execution-requests/lookup")
def execution_lookup(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    operation = body.get("operation") or ""
    idem_key = body.get("idempotency_key") or ""
    digest = body.get("request_digest") or ""
    if operation not in ("DIRECT_EXECUTION", "SERVICE_EXECUTION") or not idem_key or not isinstance(digest, str) or not digest.startswith("sha256:"):
        raise DeError("INVALID_REQUEST", "恢复参数无效")
    from .fg_cancel_intent import enrich_lookup

    if body.get("async_task_id"):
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


@app.post("/internal/v1/service-executions")
def invoke(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    idem = request.headers.get("idempotency-key", "")
    if not idem:
        raise DeError("INVALID_REQUEST", "Idempotency-Key is required")
    from .fg_service_invoke import execute_service_execution

    return execute_service_execution(auth, idem, body)


@app.post("/internal/v1/async-tasks")
def async_task_submit(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    idem = request.headers.get("idempotency-key", "")
    if not idem:
        raise DeError("INVALID_REQUEST", "Idempotency-Key is required")
    from .fg_async_tasks import submit_service_task

    return submit_service_task(auth, idem, body)


@app.get("/internal/v1/async-tasks/{task_id}")
def async_task_poll(request: Request, task_id: str):
    auth = FGAuthorization(request)
    from .fg_async_tasks import authorized_task, public_task_view

    row = authorized_task(auth, task_id)
    return public_task_view(row)


@app.post("/internal/v1/async-tasks/{task_id}/cancel")
def async_task_cancel(request: Request, task_id: str):
    auth = FGAuthorization(request)
    from .fg_async_tasks import authorized_task, cancel_task

    authorized_task(auth, task_id)
    return cancel_task(task_id)


@app.get("/internal/v1/executions/{execution_id}/evidence")
def execution_evidence(request: Request, execution_id: str):
    auth = FGAuthorization(request)
    auth.check("EXECUTION", execution_id, "evidence.read")
    return evidence_response(execution_id, auth.principal)


def _cancel_response(target_id: str, running: bool, abort_target: str) -> dict:
    base = {
        "cancel_request_id": "cancel_" + uuid.uuid4().hex[:12],
        "target_id": target_id,
    }
    if running:
        from .fg_abort_signal import async_abort_enabled, request_abort

        if async_abort_enabled():
            request_abort(abort_target)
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
    return {**base, "status": "NO_OP_ALREADY_COMPLETED",
            "message": "执行已完成，取消为无操作；不能声称已经中止进行中的远端任务"}


def _cancel_handler(request: Request, auth, target_id: str, operation: str) -> dict:
    from .fg_cancel import cancel_replay_key, record, replay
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
    idem = request.headers.get("idempotency-key", "")
    scoped_key = cancel_replay_key(auth.principal, operation, idem) if idem else ""
    if scoped_key:
        cached = replay(scoped_key)
        if cached:
            if cached.get("target_id") != target_id:
                raise DeError("IDEMPOTENCY_CONFLICT", "取消幂等键已绑定其他执行")
            return cached
    from .fg_cancel_intent import record_intent

    body = _cancel_response(target_id, running, row.get("service_execution_id") or target_id)
    if body.get("status") == "CANCEL_RECEIVED":
        record_intent(target_id)
    if scoped_key:
        body = record(scoped_key, body)
    return body


@app.post("/internal/v1/executions/{execution_id}/cancel")
def execution_cancel(request: Request, execution_id: str):
    auth = FGAuthorization(request)
    return _cancel_handler(request, auth, execution_id, "DIRECT_EXECUTION")


@app.post("/internal/v1/service-executions/{execution_id}/cancel")
def service_execution_cancel(request: Request, execution_id: str):
    auth = FGAuthorization(request)
    return _cancel_handler(request, auth, execution_id, "SERVICE_EXECUTION")
