"""F/G-only entry point. No mock routes, demo data bootstrap or C2 fallback.

Run uvicorn app.fg_api:app from ontoexec. Only input-only rules are enabled
until downstream data and scope enforcement are integrated.
"""
from contextlib import asynccontextmanager
import hashlib
import hmac
import json
import math
import os
import uuid

import httpx
from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse

from . import d, e, store
from .config import DATA_DIR
from .errors import DeError
from .fg_context import authorization

RULE_INPUTS = {
    "rule.moq.min_batch": {"qty", "min_batch"},
    "rule.capacity.overload": {"load", "capacity"},
    "rule.atp.can_commit": {"qty", "available", "earliest", "requested_date"},
}


@asynccontextmanager
async def lifespan(app):
    if not os.getenv("COGNARA_SERVICE_TOKEN") or not os.getenv("DE_FG_URL"):
        raise RuntimeError("COGNARA_SERVICE_TOKEN and DE_FG_URL are required")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    store.init()  # Deliberately do not bootstrap A/B/C snapshots or mock roles.
    yield


app = FastAPI(title="OntoExec F/G integration", lifespan=lifespan)


@app.exception_handler(DeError)
async def error_handler(request, exc):
    codes = {"AUTHORIZATION_DENIED": 403, "INVALID_REQUEST": 400,
             "VERSION_INCOMPATIBLE": 409, "ASSET_UNAVAILABLE": 404,
             "CAPABILITY_UNAVAILABLE": 503}
    return JSONResponse(status_code=codes.get(exc.code, 502),
                        content={"error": exc.to_dict()})


class FGAuthorization:
    def __init__(self, request):
        token = os.getenv("COGNARA_SERVICE_TOKEN", "")
        if not token or not hmac.compare_digest(
                request.headers.get("authorization", ""), "Bearer " + token):
            raise DeError("AUTHORIZATION_DENIED", "Invalid service credential")
        self.headers = {"Authorization": "Bearer " + token,
                        "X-Delegation-Token": request.headers.get("x-delegation-token", "")}
        purpose = request.headers.get("x-invocation-purpose", "")
        expected = "application_configuration" if request.url.path.endswith("discover") else "application_turn"
        if purpose != expected:
            raise DeError("AUTHORIZATION_DENIED", "Invalid invocation purpose")
        identity = self.callback("identity/introspect", {
            "audience": "cognitive-business", "purpose": purpose})
        self.principal = identity.get("principal_context") or {}
        if identity.get("active") is not True or not self.principal.get("actor_user_id") or not self.principal.get("tenant_id"):
            raise DeError("AUTHORIZATION_DENIED", "Invalid delegation")

    def callback(self, path, body):
        base = os.getenv("DE_FG_URL", "").rstrip("/")
        if not base:
            raise DeError("CAPABILITY_UNAVAILABLE", "F/G callback URL is missing")
        try:
            response = httpx.post(base + "/internal/v1/" + path, json=body,
                                  headers=self.headers, timeout=5)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError("Invalid callback result")
            return result
        except (httpx.HTTPError, ValueError):
            raise DeError("AUTHORIZATION_DENIED", "F/G callback failed; access denied")

    def check(self, kind, resource_id, action):
        result = self.callback("authorization/check", {
            "resource": {"type": kind, "id": resource_id}, "action": action,
            "context": {"entrypoint": "APPLICATION_RUNTIME"}})
        if result.get("decision") != "ALLOW":
            raise DeError("AUTHORIZATION_DENIED", "F/G denied resource access")
        return result

    def decide(self, principal, resource, action, context):
        # Only pure input rules are admitted below. No row scope is discarded
        # to access a dataset: all data-reading capabilities remain disabled.
        result = self.check("ASSET", resource["id"], "execution.invoke")
        return {"decision": "ALLOW", "policy_id": result.get("policy_revision"),
                "obligations": []}

    def native_principal(self):
        return {"user_id": self.principal["actor_user_id"],
                "application_id": self.principal.get("application_id", ""),
                "client_type": "AGENT"}


def rule_only(capability, payload):
    fields = RULE_INPUTS.get(payload.get("rule_ref"))
    if capability != "BASIC_RULE" or fields is None:
        raise DeError("CAPABILITY_UNAVAILABLE", "Downstream data integration is disabled; no Mock fallback")
    inputs = payload.get("inputs")
    if not isinstance(inputs, dict) or any(inputs.get(k) is None for k in fields):
        raise DeError("INVALID_REQUEST", "Explicit rule inputs are required")
    for field in fields - {"earliest", "requested_date"}:
        value = inputs[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise DeError("INVALID_REQUEST", "Rule numeric inputs must be finite and non-negative")


@app.get("/healthz")
def health():
    return {"status": "UP", "mode": "fg-de-only", "mock": False,
            "downstream_data": "NOT_INTEGRATED"}


@app.post("/internal/v1/services/discover")
def services(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    items = []
    for service in e.catalog():
        try:
            auth.check("SERVICE", service["service_id"], "service.invoke")
        except DeError:
            continue
        items.append({**service, "effective_version": service["version"]})
    return {"items": items, "next_cursor": None}


@app.post("/internal/v1/executions")
def execute(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    payload = body.get("payload") or {}
    rule_only(body.get("capability_type"), payload)
    target = body.get("target") or body.get("asset_ref") or {}
    key = request.headers.get("idempotency-key", "")
    if not key or not target.get("asset_id"):
        raise DeError("INVALID_REQUEST", "Idempotency-Key and target.asset_id are required")
    binding = [auth.principal.get(k, "") for k in (
        "tenant_id", "actor_user_id", "application_id", "application_release_id", "turn_id")]
    task_id = "fg_" + hashlib.sha256(json.dumps([binding, key]).encode()).hexdigest()[:60]
    env = {"task_id": task_id, "capability_type": body["capability_type"],
           "target": target, "payload": payload,
           "principal_context": auth.native_principal(),
           "correlation_context": {"request_id": task_id},
           "execution_options": body.get("execution_options") or {}}
    current = authorization.set(auth)
    try:
        auth.check("ASSET", target["asset_id"], "execution.invoke")
        previous = store.get_task(task_id)
        if previous and json.loads(previous["envelope"]) != env:
            raise DeError("VERSION_INCOMPATIBLE", "Idempotency key reused with different input")
        result, status = d.handle(env)
        return JSONResponse(status_code=status, content=result)
    finally:
        authorization.reset(current)


@app.post("/internal/v1/service-executions")
def invoke(request: Request, body: dict = Body(...)):
    auth = FGAuthorization(request)
    ref = body.get("service_ref") or {}
    service_id, version = ref.get("service_id"), ref.get("version")
    if not service_id or not version:
        raise DeError("INVALID_REQUEST", "An explicit service ID and version are required")
    auth.check("SERVICE", service_id, "service.invoke")
    definition = e.detail(service_id, version)
    if not any(s["service_id"] == service_id and s["version"] == version
               and s["status"] == "PUBLISHED" for s in e.catalog()):
        raise DeError("CAPABILITY_UNAVAILABLE", "Service is not published")
    # Preflight all steps before any execution; never partially run a service
    # that would read the bundled A/B/C snapshot.
    for step in definition.get("steps", []):
        if step.get("type") == "TRANSFORM":
            continue
        cap = "BASIC_RULE" if step.get("type") == "RULE" else step.get("capability_type")
        ref_rule = step.get("rule_ref") or (step.get("payload") or {}).get("rule_ref")
        if cap != "BASIC_RULE" or ref_rule not in RULE_INPUTS:
            raise DeError("CAPABILITY_UNAVAILABLE", "Service requires downstream modules outside this integration")
    current = authorization.set(auth)
    try:
        result = e.invoke(service_id, version, body.get("arguments") or {},
                          channel=body.get("channel"), principal=auth.native_principal(),
                          correlation={"request_id": uuid.uuid4().hex,
                                       "application_id": auth.principal.get("application_id", "")})
        return {"status": result["status"], "result": result.get("data"),
                "step_executions": result.get("steps", []),
                "evidence_refs": result.get("evidence_refs", []), "error": result.get("error")}
    finally:
        authorization.reset(current)
