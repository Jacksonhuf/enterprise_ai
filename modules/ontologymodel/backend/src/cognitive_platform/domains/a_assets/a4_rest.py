"""Minimal REST adapter. The trusted request dependency is closed by default."""

from dataclasses import dataclass
import json
import re
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from cognitive_platform.shared.errors import AuthorizationDenied

from .a4_model import A4Error, ContextLevel, DiscoverQuery, ExactReference, MAX_PAGE, Status, View
from .a4_service import A4Service


router = APIRouter(prefix="/api/a4", tags=["A4"])
_DISCOVER_PARAMS = frozenset({"view", "domain", "kind", "category", "technical_type", "tag", "status", "after", "limit",
                              "query", "clues", "expanded", "prefer_kinds", "unit_kind", "include_related", "cursor"})
_EXACT_PARAMS = {"version", "digest", "activation_revision", "iri", "semantic_kind", "annotation_revision"}
_HTTP_ERRORS = {"INVALID_REQUEST": 400, "NOT_FOUND": 404, "UNAVAILABLE": 503, "RESPONSE_LIMIT": 503, "CURSOR_STALE": 409}


@dataclass(frozen=True, repr=False)
class A4Request:
    service: A4Service
    evidence: object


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
    if trusted is None:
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
    if trusted is None:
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
