"""Explicit standalone host for the trusted A/B/C HTTP facade.

The default ``cognitive_platform.main:app`` remains a fail-closed development
entry point. Production hosts opt in through this module and provide an
adapter that owns identity verification, policy decisions, database
connections, and readiness checks.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
import importlib
import json
import os
import re
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from cognitive_platform.abc_provider import AbcProviders
from cognitive_platform.c1_http import C1GraphHttpBinding, mount_c1_http
from cognitive_platform.c2_http import mount_c2_http
from cognitive_platform.composition import (
    TrustedHttpRuntime,
    compose_api,
    compose_route_inventory,
)


_ADAPTER = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*:[A-Za-z_][A-Za-z0-9_]*$")
_ENVIRONMENTS = frozenset({"test", "preprod", "production"})
_TRACE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_A4_CONTEXT = re.compile(r"/api/a4/assets/[a-f0-9]{32}/context")


class TrustedHostConfigurationError(ValueError):
    """Raised when the standalone host cannot establish a trusted assembly."""


@dataclass(frozen=True, repr=False)
class TrustedHostSettings:
    """Deployment settings required before a trusted adapter is invoked.

    The issuer, audience, and JWKS URL describe the identity trust boundary.
    Adapters may use them to verify tokens locally or to corroborate a
    separately configured introspection endpoint. Secrets remain in the
    adapter's environment and are not stored on this object.
    """

    adapter: str
    environment: str
    issuer: str
    audience: str
    jwks_url: str
    mysql_database: str
    identity_mode: str = "jwks"

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "TrustedHostSettings":
        values = os.environ if environ is None else environ
        settings = cls(
            adapter=values.get("TRUSTED_HOST_ADAPTER", "").strip(),
            environment=values.get("TRUSTED_HOST_ENV", "").strip().lower(),
            issuer=values.get("TRUSTED_HOST_ISSUER", "").strip(),
            audience=values.get("TRUSTED_HOST_AUDIENCE", "").strip(),
            jwks_url=values.get("TRUSTED_HOST_JWKS_URL", "").strip(),
            mysql_database=values.get("MYSQL_DATABASE", "").strip(),
            identity_mode=values.get("TRUSTED_HOST_IDENTITY_MODE", "jwks").strip().lower(),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if _ADAPTER.fullmatch(self.adapter) is None:
            raise TrustedHostConfigurationError(
                "TRUSTED_HOST_ADAPTER must use the form module:callable"
            )
        if self.environment not in _ENVIRONMENTS:
            raise TrustedHostConfigurationError(
                "TRUSTED_HOST_ENV must be test, preprod, or production"
            )
        if not self.mysql_database:
            raise TrustedHostConfigurationError("MYSQL_DATABASE is required")
        if self.identity_mode not in {"jwks", "weknora-local", "authkit-p2"}:
            raise TrustedHostConfigurationError(
                "TRUSTED_HOST_IDENTITY_MODE must be jwks, weknora-local or authkit-p2"
            )
        if self.identity_mode == "authkit-p2":
            if (self.environment != "preprod" or self.mysql_database != "cognitive_platform_metadata"
                    or self.adapter != "cognitive_platform.weknora_preprod_host:build_bindings"):
                raise TrustedHostConfigurationError("AuthKit P2 mode requires the exact isolated host")
        if self.environment == "test":
            return
        if not self.issuer or not self.audience:
            raise TrustedHostConfigurationError(
                "TRUSTED_HOST_ISSUER and TRUSTED_HOST_AUDIENCE are required outside test"
            )
        if self.identity_mode == "jwks" and not self.jwks_url.startswith("https://"):
            raise TrustedHostConfigurationError(
                "TRUSTED_HOST_JWKS_URL must be HTTPS outside test"
            )


def _always_ready() -> None:
    return None


@dataclass(frozen=True, repr=False)
class TrustedHostBindings:
    """Concrete providers and request authority supplied by a deployment adapter."""

    providers: AbcProviders
    runtime: TrustedHttpRuntime
    readiness: Callable[[], None] = field(default=_always_ready, repr=False)
    c1_graph: C1GraphHttpBinding | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.providers, AbcProviders):
            raise TypeError("providers must be AbcProviders")
        if not isinstance(self.runtime, TrustedHttpRuntime):
            raise TypeError("runtime must be TrustedHttpRuntime")
        if not callable(self.readiness):
            raise TypeError("readiness must be callable")
        if self.c1_graph is not None and not isinstance(self.c1_graph, C1GraphHttpBinding):
            raise TypeError("c1_graph must be C1GraphHttpBinding")


def _load_adapter(settings: TrustedHostSettings) -> TrustedHostBindings:
    module_name, separator, attribute = settings.adapter.partition(":")
    if not separator:
        raise TrustedHostConfigurationError("trusted host adapter is not configured")
    try:
        factory = getattr(importlib.import_module(module_name), attribute)
    except (ImportError, AttributeError):
        raise TrustedHostConfigurationError("trusted host adapter could not be loaded") from None
    if not callable(factory):
        raise TrustedHostConfigurationError("trusted host adapter must be callable")
    try:
        bindings = factory(settings)
    except Exception:
        raise TrustedHostConfigurationError("trusted host adapter initialization failed") from None
    if not isinstance(bindings, TrustedHostBindings):
        raise TrustedHostConfigurationError(
            "trusted host adapter must return TrustedHostBindings"
        )
    return bindings


def _ready(readiness: Callable[[], None]) -> bool:
    try:
        readiness()
    except Exception:
        return False
    return True


def create_app(
    *,
    settings: TrustedHostSettings | None = None,
    adapter_factory: Callable[[TrustedHostSettings], TrustedHostBindings] | None = None,
) -> FastAPI:
    """Create the standalone trusted host.

    ``adapter_factory`` is intended for host integration tests. Normal
    deployments select an adapter with ``TRUSTED_HOST_ADAPTER``.
    """

    resolved = settings or TrustedHostSettings.from_env()
    resolved.validate()
    bindings = (
        adapter_factory(resolved)
        if adapter_factory is not None
        else _load_adapter(resolved)
    )
    if not isinstance(bindings, TrustedHostBindings):
        raise TrustedHostConfigurationError(
            "adapter must return TrustedHostBindings"
        )

    original = bindings.runtime

    def gated_evidence(request: Request) -> object | None:
        if not _ready(bindings.readiness):
            return None
        return original.a4_evidence(request)

    def gated_verify_bearer(token: str) -> object:
        bindings.readiness()
        return original.verify_bearer(token)

    runtime = TrustedHttpRuntime(
        a4_evidence=gated_evidence,
        verify_bearer=gated_verify_bearer,
        workbench=original.workbench,
        model_scope=original.model_scope,
    )
    app = compose_api(
        bindings.providers, replace(runtime, a4_evidence=original.a4_evidence), a4_readiness=bindings.readiness,
    )
    mount_c2_http(app, bindings.providers, runtime)
    if bindings.c1_graph is not None:
        def capability_evidence(request: Request) -> object | None:
            # Discovery must distinguish an unavailable authority from a scope denial.
            bindings.readiness()
            return original.a4_evidence(request)

        mount_c1_http(app, bindings.providers, runtime, bindings.c1_graph,
                      capability_evidence=capability_evidence)
    app.state.trusted_host_environment = resolved.environment
    app.state.trusted_host_audience = resolved.audience
    app.state.trusted_host_routes = compose_route_inventory(app)

    trace_path = (
        os.getenv("ABC_MODULE_TRACE_LOG", "").strip()
        or os.getenv("COGNARA_MODULE_TRACE_LOG", "").strip()
    )
    if trace_path:
        @app.middleware("http")
        async def module_trace(request: Request, call_next):
            path = request.url.path
            operation = (
                "semantic_query" if path == "/c2/v1/semantic-query"
                else "graph_query" if path == "/c1/v1/graph-query" and bindings.c1_graph is not None
                else "graph_capabilities" if path == "/c1/v1/graph-capabilities" and bindings.c1_graph is not None
                else "asset_context" if _A4_CONTEXT.fullmatch(path)
                else "asset_discover" if path == "/api/a4/assets"
                else None
            )
            if operation is None:
                return await call_next(request)
            started = time.perf_counter()
            response = await call_next(request)
            status = response.status_code
            if status in (401, 403):
                result = "DENIED"
            elif status == 404:
                result = "NOT_FOUND"
            elif status >= 500:
                result = "ERROR"
            elif status >= 400:
                result = "INVALID"
            else:
                result = "OK"
            entry = {
                "at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "module": "A/B/C",
                "action": operation,
                "input": {"method": request.method},
                "output": {"http_status": status},
                "result": result,
                "duration_ms": int((time.perf_counter() - started) * 1000),
            }
            for field, header in (("call_id", "X-Request-ID"), ("trace_id", "X-Trace-ID")):
                values = request.headers.getlist(header)
                if len(values) == 1 and _TRACE_ID.fullmatch(values[0]):
                    entry[field] = values[0]
            try:
                with open(trace_path, "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
            except OSError:
                pass
            return response

    @app.get("/readyz")
    def readiness() -> JSONResponse:
        ready = _ready(bindings.readiness)
        return JSONResponse(
            {"status": "ready" if ready else "unavailable"},
            status_code=200 if ready else 503,
            headers={"Cache-Control": "no-store"},
        )

    return app


def app_from_env() -> FastAPI:
    """Uvicorn factory used by the standalone production deployment."""

    return create_app()
