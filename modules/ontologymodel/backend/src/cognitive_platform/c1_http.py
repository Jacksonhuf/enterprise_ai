"""Opt-in trusted HTTP adapter for C1 graph selectors and bounded facts."""

from collections.abc import Callable
from dataclasses import dataclass
import json
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.requests import ClientDisconnect

from cognitive_platform.abc_provider import AbcProviders
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.a_assets.a4_model import asset_key
from cognitive_platform.domains.c_resources.c1_graph_access import (
    C1GraphAccess,
    GraphKey,
    GraphRequest,
)
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied


@dataclass(frozen=True)
class C1GraphTarget:
    """An exact published graph key and read budgets selected by the host."""

    key: GraphKey
    nodes: int
    edges: int
    response_bytes: int
    timeout: float


@dataclass(frozen=True, repr=False)
class C1GraphHttpBinding:
    """Resolve the current asset-to-graph binding for the delegated principals.

    The resolver must only return a target authorized for both principals for
    this asset, or return None. It is called before and after the read, and must
    not select keys or budgets from caller-supplied query terms.
    """

    access: C1GraphAccess
    resolve: Callable[[object, str], C1GraphTarget | None]

    def __post_init__(self) -> None:
        if not isinstance(self.access, C1GraphAccess) or not callable(self.resolve):
            raise TypeError("graph binding requires C1GraphAccess and a resolver")


class _GraphAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    asset_id: str


class _GraphQuery(_GraphAsset):
    start: str = Field(min_length=1, max_length=1024)
    predicate: str = Field(min_length=1, max_length=1024)
    direction: Literal["OUT", "IN"]
    depth: int = Field(ge=1, le=8)


_MAX_BODY_BYTES = 32_768  # Allows two 1024-character strings in escaped JSON.
# At most eight per-asset descriptions are combined by the bounded MCP discovery
# path. Cap the ASCII representation used on that wire, not graph fact bytes.
_MAX_CAPABILITIES_BYTES = 64 * 1024
_C1_STATUS = {
    "INVALID_INPUT": 400,
    "GRAPH_CHANGED": 409,
    "GRAPH_CYCLE": 409,
    "GRAPH_INCOMPLETE": 409,
    "GRAPH_TYPE_MISMATCH": 409,
    "GRAPH_VERSION_MISMATCH": 409,
    "GRAPH_LIMIT": 429,
    "GRAPH_UNAVAILABLE": 503,
    "GRAPH_TIMEOUT": 504,
}


def _error(code: str, status: int) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code}},
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def mount_c1_http(
    app: FastAPI,
    providers: AbcProviders,
    runtime: TrustedHttpRuntime,
    binding: C1GraphHttpBinding,
    *,
    capability_evidence: Callable[[Request], object | None] | None = None,
) -> None:
    """Expose C1 graph capabilities and facts to the same delegated callers."""

    def read(evidence: object, request: _GraphAsset) -> dict:
        scope = AccessRequest(
            "a4.context.summary", "a4.asset", frozenset({f"a1/asset/{request.asset_id}"})
        )
        providers.authorize(evidence, scope)
        target = binding.resolve(evidence, request.asset_id)
        if type(target) is not C1GraphTarget:
            raise AuthorizationDenied()
        budgets = dict(nodes=target.nodes, edges=target.edges, response_bytes=target.response_bytes,
                       timeout=target.timeout)
        if isinstance(request, _GraphQuery):
            result = binding.access.read(evidence, GraphRequest(
                target.key, request.start, request.predicate, request.direction, request.depth, **budgets
            ))
        else:
            result = {"asset_id": request.asset_id, **binding.access.describe(evidence, target.key, **budgets)}
        providers.authorize(evidence, scope)
        if binding.resolve(evidence, request.asset_id) != target:
            raise AuthorizationDenied()
        return result

    async def handle(request: Request, schema: type[_GraphAsset], resolve_evidence) -> JSONResponse:
        try:
            evidence = await run_in_threadpool(resolve_evidence, request)
            if evidence is None:
                return _error("AUTHORIZATION_DENIED", 401 if schema is _GraphAsset else 403)
            media_type = request.headers.get("content-type", "").split(";", 1)[0]
            if media_type.strip().lower() != "application/json":
                return _error("INVALID_REQUEST", 400)
            payload = bytearray()
            async for chunk in request.stream():
                if len(payload) + len(chunk) > _MAX_BODY_BYTES:
                    return _error("INVALID_REQUEST", 413)
                payload.extend(chunk)
            try:
                query = schema.model_validate(
                    json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)
                )
            except (ValidationError, ValueError, RecursionError):
                return _error("INVALID_REQUEST", 400)
            if not asset_key(query.asset_id):
                return _error("INVALID_REQUEST", 400)
            result = await run_in_threadpool(read, evidence, query)
            if (schema is _GraphAsset
                    and len(json.dumps(result, ensure_ascii=True, separators=(",", ":"))) > _MAX_CAPABILITIES_BYTES):
                return _error("GRAPH_LIMIT", 429)
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except AuthorizationDenied:
            return _error("AUTHORIZATION_DENIED", 403)
        except ClientDisconnect:
            return _error("INVALID_REQUEST", 400)
        except C1Error as exc:
            if exc.code in _C1_STATUS:
                return _error(exc.code, _C1_STATUS[exc.code])
            return _error("GRAPH_UNAVAILABLE", 503)
        except Exception:
            return _error("GRAPH_UNAVAILABLE", 503)

    @app.post("/c1/v1/graph-query")
    async def graph_query(request: Request) -> JSONResponse:
        return await handle(request, _GraphQuery, runtime.a4_evidence)

    @app.post("/c1/v1/graph-capabilities")
    async def graph_capabilities(request: Request) -> JSONResponse:
        return await handle(request, _GraphAsset, capability_evidence or runtime.a4_evidence)
