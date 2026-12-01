"""One deployment entry point for the public D/E API and the trusted F/G API.

The two route families intentionally keep separate security contracts:

* ``/internal/v1/*`` is the F/G integration surface. It requires the shared
  service credential, a delegation token, an invocation purpose and live F/G
  identity/authorization callbacks.
* ``/d/v1/*``, ``/e/v1/*`` and ``/g/v1/*`` are the standalone OntoExec public
  API. Their request-supplied principals are not trusted as F/G identities.

Only the public business families are composed here. Local mock, demo, dev and
console routes remain exclusive to ``app.api:app`` so a deployment cannot
accidentally advertise mocks as part of the integration entry point.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from . import api as public_api
from . import fg_api
from .errors import DeError


PUBLIC_BUSINESS_PREFIXES = ("/d/v1/", "/e/v1/", "/g/v1/")


@asynccontextmanager
async def lifespan(instance: FastAPI) -> AsyncIterator[None]:
    """Use the F/G lifecycle so trusted stores and event workers are available."""
    async with fg_api.lifespan(instance):
        yield


def _copy_business_routes(
    target: FastAPI,
    source: FastAPI,
    *,
    public: bool,
) -> None:
    """Copy route objects while leaving each app's generated docs routes alone."""
    for route in source.router.routes:
        path = getattr(route, "path", "")
        if public:
            if not path.startswith(PUBLIC_BUSINESS_PREFIXES):
                continue
        elif path != "/healthz" and not path.startswith("/internal/v1/"):
            continue
        target.router.routes.append(route)


app = FastAPI(
    title="OntoExec API compatibility",
    version="0.1.0",
    lifespan=lifespan,
    description=(
        "Public D/E business contracts plus the trusted F/G /internal/v1 "
        "integration surface."
    ),
)
app.state.api_contract_mode = "compat"

# Keep the trusted health/request-ID/error behavior authoritative. Public routes
# reachable through this entry point therefore never get an unidentifiable
# request or a FastAPI-default validation envelope.
app.middleware("http")(fg_api.request_id_response_header)
app.add_exception_handler(DeError, fg_api.error_handler)
app.add_exception_handler(RequestValidationError, fg_api.request_validation_handler)

# Internal routes are copied first. In particular, /healthz resolves to the F/G
# aggregate health probe rather than the public API's simpler readiness shape.
_copy_business_routes(app, fg_api.app, public=False)
_copy_business_routes(app, public_api.app, public=True)
