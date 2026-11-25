"""Local-only HTTP entry points for the explicitly installed ABC-VAL workbench."""

from base64 import b64decode
from binascii import Error as Base64Error
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.concurrency import run_in_threadpool

from cognitive_platform.abc_val_workbench import WorkbenchError
from cognitive_platform.be08_integration import IntegrationError
from cognitive_platform.domains.c_resources.c2_model import C2Error
from cognitive_platform.shared.errors import AuthorizationDenied


router = APIRouter(include_in_schema=False)
HOST = "127.0.0.1"
PORT = 18730
ORIGIN = f"http://{HOST}:{PORT}"
PAGE = Path(__file__).with_name("abc_val_workbench.html")
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
           "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY"}


@dataclass(frozen=True)
class LocalWorkbench:
    operator_proof: bytes = field(repr=False)
    service: object = field(default=None, repr=False)
    reason: str = "ENVIRONMENT_NOT_READY"


class QueryBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case: Literal["vip", "key"]
    operation: Literal["places", "orders", "chain", "count_orders"]


def _json(value, status=200, headers=None):
    return JSONResponse(value, status_code=status, headers=HEADERS | (headers or {}))


def _error(code, status, reason=None, headers=None):
    return _json({"error": {"code": code, **({"reason": reason} if reason else {})}}, status, headers)


def _local(request):
    state = getattr(request.app.state, "abc_val", None)
    if not isinstance(state, LocalWorkbench):
        raise WorkbenchError("NOT_READY", reason="WORKBENCH_DISABLED")
    if (request.client is None or request.client.host != HOST or request.headers.get("host") != f"{HOST}:{PORT}"):
        raise WorkbenchError("DENIED", 403)
    try:
        scheme, encoded = request.headers.get("authorization", "").split(" ", 1)
        credentials = b64decode(encoded, validate=True) if scheme.lower() == "basic" and len(encoded) < 1024 else b""
        user, _, password = credentials.partition(b":")
    except (ValueError, Base64Error):
        user, password = b"", b""
    if user != b"operator" or not compare_digest(sha256(password).digest(), state.operator_proof):
        raise WorkbenchError("OPERATOR_AUTH_REQUIRED", 401)
    return state


def _case(request):
    params = request.query_params.multi_items()
    if not params:
        return "vip"
    if len(params) != 1 or params[0][0] != "case" or params[0][1] not in ("vip", "key"):
        raise WorkbenchError("INVALID_REQUEST", 400)
    return params[0][1]


def _failure(error):
    if isinstance(error, WorkbenchError):
        challenge = {"WWW-Authenticate": 'Basic realm="ABC-VAL", charset="UTF-8"'} if error.status == 401 else None
        return _error(error.code, error.status, error.reason, challenge)
    if isinstance(error, AuthorizationDenied):
        return _error("NOT_FOUND_OR_DENIED", 404)
    if isinstance(error, (C2Error, IntegrationError)):
        if error.code in {"QUERY_DENIED", "AUTHORIZATION_DENIED", "SCOPE_UNENFORCEABLE"}:
            return _error("NOT_FOUND_OR_DENIED", 404)
        return _error("NOT_READY", 503, error.code)
    return _error("NOT_READY", 503, "DEPENDENCY_UNAVAILABLE")


@router.get("/abc-val")
def page(request: Request):
    try:
        _local(request)
    except WorkbenchError as error:
        return _failure(error)
    nonce = token_urlsafe(24)
    return HTMLResponse(PAGE.read_text(encoding="utf-8").replace("__CSP_NONCE__", nonce), headers=HEADERS | {
        "Content-Security-Policy": f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
                                   "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    })


@router.get("/api/abc-val/status")
def status(request: Request):
    try:
        state, case = _local(request), _case(request)
        if state.service is None:
            return _json({"status": "NOT_READY", "ontop": {"available": False, "reason": state.reason}})
        return _json(state.service.status(case))
    except Exception as error:
        return _failure(error)


@router.post("/api/abc-val/query")
async def query(request: Request):
    try:
        state = _local(request)
        if request.headers.get("origin") != ORIGIN or request.headers.get("x-abc-val-request") != "workbench":
            raise WorkbenchError("DENIED", 403)
        if request.query_params or request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise WorkbenchError("INVALID_REQUEST", 400)
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > 1024:
                raise WorkbenchError("INVALID_REQUEST", 413)
            content.extend(chunk)
        try:
            parsed = QueryBody.model_validate_json(content)
        except ValidationError as error:
            raise WorkbenchError("INVALID_REQUEST", 400) from error
        if state.service is None:
            raise WorkbenchError("NOT_READY", reason=state.reason)
        return _json(await run_in_threadpool(state.service.query, parsed.case, parsed.operation))
    except Exception as error:
        return _failure(error)


@router.get("/api/abc-val/evidence/{evidence_id}")
def evidence(request: Request, evidence_id: str):
    try:
        state, case = _local(request), _case(request)
        if len(evidence_id) != 32 or any(c not in "0123456789abcdef" for c in evidence_id):
            raise AuthorizationDenied()
        if state.service is None:
            raise WorkbenchError("NOT_READY", reason=state.reason)
        return _json(state.service.evidence(case, evidence_id))
    except Exception as error:
        return _failure(error)
