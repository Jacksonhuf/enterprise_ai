"""Explicit trusted-host composition for A/B/C HTTP facades."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request

from cognitive_platform.abc_provider import AbcProviders
from cognitive_platform.abc_val_rest import LocalWorkbench
from cognitive_platform.abc_val_rest import router as abc_val_router
from cognitive_platform.api.health import router as health_router
from cognitive_platform.authoring_rest import bind_authoring
from cognitive_platform.authoring_rest import router as authoring_router
from cognitive_platform.domains.a_assets.a4_rest import A4Request, a4_request
from cognitive_platform.domains.a_assets.a4_rest import consumer_router as a4_consumer_router
from cognitive_platform.domains.a_assets.a4_rest import router as a4_router
from cognitive_platform.domains.b_cognition.b1_model import Model
from cognitive_platform.workbench_rest import mount_workbench


@dataclass(frozen=True, repr=False)
class TrustedHttpRuntime:
    """Per-request evidence and optional operator workbench from the host."""

    a4_evidence: Callable[[Request], object | None]
    verify_bearer: Callable[[str], object]
    workbench: LocalWorkbench | None = None
    model_scope: Callable[[object], tuple[Model, ...]] | None = None


def compose_api(
    providers: AbcProviders,
    runtime: TrustedHttpRuntime,
    *,
    app: FastAPI | None = None,
    a4_readiness: Callable[[], None] | None = None,
) -> FastAPI:
    """Mount A/B/C facades with host-owned evidence and authorization.

    This function never creates database connections, identities or policies.
    The trusted host builds ``AbcProviders`` and supplies verified request
    evidence. The default ``cognitive_platform.main:app`` remains fail-closed.
    """
    if not isinstance(providers, AbcProviders):
        raise TypeError("providers must be AbcProviders")
    if not isinstance(runtime, TrustedHttpRuntime):
        raise TypeError("runtime must be TrustedHttpRuntime")
    target = app or FastAPI(title="Composed Enterprise Cognitive Platform")
    target.include_router(health_router)
    target.include_router(a4_router)
    target.include_router(a4_consumer_router)
    target.include_router(authoring_router)
    target.include_router(abc_val_router)

    def trusted_a4(request: Request) -> A4Request | None:
        try:
            if a4_readiness is not None:
                a4_readiness()
            evidence = runtime.a4_evidence(request)
        except Exception:
            # Preserve A4's unavailable response without exposing authority diagnostics.
            return None
        return A4Request(providers.a4, evidence)

    target.dependency_overrides[a4_request] = trusted_a4
    bind_authoring(
        target,
        assets=providers.assets,
        models=providers.models,
        verify_bearer=runtime.verify_bearer,
        model_scope=runtime.model_scope,
    )
    if providers.asset_workbench is not None:
        mount_workbench(target, providers.asset_workbench, runtime.verify_bearer)
    if providers.model_workbench is not None:
        mount_workbench(target, providers.model_workbench, runtime.verify_bearer, b1=True)
    if providers.term_workbench is not None:
        mount_workbench(target, providers.term_workbench, runtime.verify_bearer, terms=True)
    if providers.metric_workbench is not None:
        mount_workbench(target, providers.metric_workbench, runtime.verify_bearer, metrics=True)
    if providers.rule_workbench is not None:
        mount_workbench(target, providers.rule_workbench, runtime.verify_bearer, rules=True)
    if providers.knowledge_workbench is not None:
        mount_workbench(target, providers.knowledge_workbench, runtime.verify_bearer, knowledge=True)
    if providers.method_workbench is not None:
        mount_workbench(target, providers.method_workbench, runtime.verify_bearer, methods=True)
    if providers.resource_workbench is not None:
        mount_workbench(target, providers.resource_workbench, runtime.verify_bearer, resources=True)
    if providers.mapping_workbench is not None:
        mount_workbench(target, providers.mapping_workbench, runtime.verify_bearer, mappings=True)
    if runtime.workbench is not None:
        target.state.abc_val = runtime.workbench
    return target


def compose_route_inventory(app: FastAPI) -> dict[str, Any]:
    """Return a secret-free inventory for startup diagnostics."""
    paths = sorted(app.openapi().get("paths", {}))
    return {
        "health": "/health" in paths,
        "a4": any(path.startswith("/api/a4/") for path in paths),
        "authoring": any(path.startswith("/api/a1/") or path.startswith("/api/b1/") for path in paths),
        "abc_val": any(path.startswith("/api/abc-val/") for path in paths),
        "path_count": len(paths),
    }
