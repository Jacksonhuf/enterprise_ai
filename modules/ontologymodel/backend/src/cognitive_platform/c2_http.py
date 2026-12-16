"""Trusted HTTP adapter for one exact C2 semantic query request."""

from __future__ import annotations

from time import monotonic

from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from cognitive_platform.abc_provider import AbcProviders
from cognitive_platform.composition import TrustedHttpRuntime
from cognitive_platform.domains.c_resources.c2_model import C2Error, QueryRequest
from cognitive_platform.shared.errors import AuthorizationDenied


def _error(code: str, status: int) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code}},
        headers={"Cache-Control": "no-store"},
    )


def mount_c2_http(app: FastAPI, providers: AbcProviders, runtime: TrustedHttpRuntime) -> None:
    """Mount the D/E-facing C2 query contract using F/G delegation evidence."""

    @app.post("/c2/v1/semantic-query")
    def semantic_query(request: Request, body: dict = Body(...)) -> JSONResponse:
        try:
            evidence = runtime.a4_evidence(request)
            if evidence is None:
                return _error("AUTHORIZATION_DENIED", 403)
            query_ir = body.get("query_ir")
            if not isinstance(query_ir, dict):
                return _error("INVALID_REQUEST", 400)
            query_request = QueryRequest.model_validate(query_ir)
            started = monotonic()
            result = providers.c2_query.execute_semantic_query(evidence, query_request)
            duration_ms = int((monotonic() - started) * 1000)
            columns = sorted(result.rows[0]) if result.rows else []
            rows = [
                {name: value.value for name, value in row.items()}
                for row in result.rows
            ]
            generated = {"sparql_digest": result.config.ref.digest}
            if result.submitted_sparql_digest is not None:
                generated["submitted_sparql_digest"] = result.submitted_sparql_digest
            return JSONResponse(
                {
                    "rows": rows,
                    "row_count": len(rows),
                    "columns": columns,
                    "meta": {
                        "duration_ms": duration_ms,
                        "call_id": result.call_id,
                        "scope_ref": result.scope_ref,
                        "config": result.config.ref.model_dump(mode="json"),
                        # A5 mapping revision proves which mapping produced the
                        # rows independently of the C2 runtime config revision.
                        "mapping_revision": result.config.dependencies.mapping_revision,
                        "has_more": result.has_more,
                        "generated": generated,
                    },
                },
                headers={"Cache-Control": "no-store"},
            )
        except ValidationError:
            return _error("INVALID_REQUEST", 400)
        except AuthorizationDenied:
            return _error("AUTHORIZATION_DENIED", 403)
        except C2Error as exc:
            status = {
                "QUERY_DENIED": 403,
                "QUERY_TERM_UNSUPPORTED": 400,
                "QUERY_SHAPE_UNSUPPORTED": 400,
                "SCOPE_UNENFORCEABLE": 403,
                "SCOPE_RESULT_MISMATCH": 409,
                "CONFIG_NOT_FOUND": 404,
                "CONFIG_NOT_ACTIVE": 409,
                "DEPENDENCY_CHANGED": 409,
                "DEPENDENCY_UNAVAILABLE": 503,
                "ONTOP_UNAVAILABLE": 503,
                "ONTOP_TIMEOUT": 504,
                "RUNTIME_STORE_UNAVAILABLE": 503,
                "AUDIT_UNAVAILABLE": 503,
                "PAGE_LIMIT": 429,
                "RESULT_LIMIT": 429,
                "RESULT_BYTES_LIMIT": 429,
            }.get(exc.code, 502)
            return _error(exc.code, status)
        except (OSError, ValueError, TypeError):
            return _error("EXECUTION_ERROR", 502)
