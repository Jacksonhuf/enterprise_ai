"""Minimal REST adapter. The trusted request dependency is closed by default."""

from asyncio import timeout
from dataclasses import dataclass
import json
import re
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from cognitive_platform.shared.errors import AuthorizationDenied

from . import a4_consumer_v2 as v2
from .a4_consumer import BundleError, BundleRequest, BundleResponse, REQUEST_BYTES
from .a4_model import A4Error, A4Reader, ContextLevel, DiscoverQuery, ExactReference, MAX_PAGE, Status, View


router = APIRouter(prefix="/api/a4", tags=["A4"])
consumer_router = APIRouter(prefix="/api/a4", tags=["A4"])
_DISCOVER_PARAMS = frozenset({"view", "domain", "kind", "category", "technical_type", "tag", "status", "after", "limit",
                              "query", "clues", "expanded", "prefer_kinds", "unit_kind", "include_related", "cursor"})
_EXACT_PARAMS = {"version", "digest", "activation_revision", "iri", "semantic_kind", "annotation_revision"}
_HTTP_ERRORS = {"INVALID_REQUEST": 400, "NOT_FOUND": 404, "UNAVAILABLE": 503, "RESPONSE_LIMIT": 503, "CURSOR_STALE": 409}
_BUNDLE_ERRORS = {
    "INVALID_REQUEST": 400, "AUTHENTICATION_REQUIRED": 401, "ASSET_UNAVAILABLE": 404,
    "REQUEST_LIMIT": 413, "RESPONSE_LIMIT": 413, "UNAVAILABLE": 503,
}


@dataclass(frozen=True, repr=False)
class A4Request:
    service: A4Reader
    evidence: object | None


def a4_request() -> A4Request | None:
    """Overridable by trusted application composition; never parses requester identity."""
    return None


TrustedRequest = Annotated[A4Request | None, Depends(a4_request)]


def _response(body, status=200):
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def _error(code):
    return _response({"error": {"code": code}}, _HTTP_ERRORS[code])


def _params(request, allowed):
    if len(request.scope["query_string"]) > 2048:
        raise A4Error("INVALID_REQUEST")
    params = request.query_params
    items = params.multi_items()
    if len(items) != len(params) or not params.keys() <= allowed:
        raise A4Error("INVALID_REQUEST")
    return dict(params)


@router.get("/assets")
def discover(request: Request, trusted: TrustedRequest):
    if trusted is None or trusted.evidence is None:
        return _error("UNAVAILABLE")
    try:
        params = _params(request, _DISCOVER_PARAMS)
        limit = params.pop("limit", str(MAX_PAGE))
        if re.fullmatch(r"[1-9][0-9]?", limit) is None:
            return _error("INVALID_REQUEST")
        for field in ("clues", "expanded", "prefer_kinds"):
            if field in params:
                values = json.loads(params[field])
                if type(values) is not list:
                    return _error("INVALID_REQUEST")
                params[field] = tuple(values)
        related = params.pop("include_related", "true")
        if related not in ("true", "false"):
            return _error("INVALID_REQUEST")
        query = DiscoverQuery(
            view=View(params.pop("view", View.CONSUMER)),
            status=Status(params.pop("status")) if "status" in params else None,
            limit=int(limit),
            include_related=related == "true",
            **params,
        )
    except (A4Error, ValueError):
        return _error("INVALID_REQUEST")
    return _read(trusted.service.discover, trusted.evidence, query)


@router.get("/assets/{asset_id}/context")
def get_context(request: Request, asset_id: str, trusted: TrustedRequest):
    if trusted is None or trusted.evidence is None:
        return _error("UNAVAILABLE")
    try:
        params = _params(request, {"view", "level"} | _EXACT_PARAMS)
        level = ContextLevel(params.pop("level", ContextLevel.SUMMARY))
        view = View(params.pop("view", View.CONSUMER))
        for field in ("activation_revision", "annotation_revision"):
            if field in params:
                if re.fullmatch(r"[1-9][0-9]{0,19}", params[field]) is None:
                    return _error("INVALID_REQUEST")
                params[field] = int(params[field])
        exact = ExactReference(**params) if params else None
    except (A4Error, ValueError, TypeError):
        return _error("INVALID_REQUEST")
    if exact is None:
        return _read(trusted.service.get_context, trusted.evidence, asset_id, level=level, view=view)
    return _read(trusted.service.get_context, trusted.evidence, asset_id, level=level, view=view, exact=exact)


def _read(read, *args, **kwargs):
    try:
        return _response(read(*args, **kwargs))
    except AuthorizationDenied:
        return _error("NOT_FOUND")
    except A4Error as error:
        return _error(error.code if error.code in _HTTP_ERRORS else "UNAVAILABLE")
    except Exception:
        return _error("UNAVAILABLE")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("Invalid JSON constant")


def _bundle_request_schema(model):
    schema = model.model_json_schema()
    definitions = schema.pop("$defs")

    def inline(value):
        if isinstance(value, dict):
            if "$ref" in value:
                return inline(definitions[value["$ref"].split("/")[-1]])
            return {key: inline(child) for key, child in value.items()}
        if isinstance(value, list):
            return [inline(child) for child in value]
        return value

    return inline(schema)


async def _bundle_query(request):
    if (request.scope["query_string"]
            or request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json"):
        raise A4Error("INVALID_REQUEST")
    body = bytearray()
    async with timeout(15):
        async for chunk in request.stream():
            if len(body) + len(chunk) > REQUEST_BYTES:
                raise A4Error("REQUEST_LIMIT")
            body.extend(chunk)
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        model = v2.BundleRequest if isinstance(data, dict) and "contract_revision" in data else BundleRequest
        return model.model_validate(data).query()
    except (ValueError, RecursionError, AuthorizationDenied):
        raise A4Error("INVALID_REQUEST") from None


@consumer_router.post(
    "/context-bundle", response_model=BundleResponse | v2.BundleResponse,
    responses={status: {"model": BundleError} for status in set(_BUNDLE_ERRORS.values())},
    openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
        "schema": {"oneOf": [_bundle_request_schema(BundleRequest), _bundle_request_schema(v2.BundleRequest)]},
    }}}},
)
async def get_context_bundle(request: Request, trusted: TrustedRequest):
    started = monotonic()
    code = "UNAVAILABLE"
    if trusted is not None and trusted.evidence is None:
        code = "AUTHENTICATION_REQUIRED"
    elif trusted is not None:
        try:
            query = await _bundle_query(request)
            if monotonic() - started >= query.budget.seconds:
                raise A4Error("UNAVAILABLE")
            document = await run_in_threadpool(trusted.service.get_context_bundle, trusted.evidence, query)
            model = v2.BundleResponse if query.version == 2 else BundleResponse
            result = _response(model.model_validate(document).model_dump(mode="json", exclude_unset=True))
            if monotonic() - started >= query.budget.seconds:
                raise A4Error("UNAVAILABLE")
            if len(result.body) > query.budget.response_bytes:
                raise A4Error("RESPONSE_LIMIT")
            return result
        except AuthorizationDenied:
            code = "ASSET_UNAVAILABLE"
        except A4Error as error:
            if error.code in _BUNDLE_ERRORS:
                code = error.code
        except Exception:
            pass
    return _response({"error": {"code": code}}, _BUNDLE_ERRORS[code])
