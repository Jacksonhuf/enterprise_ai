"""D/E consumer adapter for INT-02 AbcProviders (Issue #240).

Converts a narrow, fail-closed D/E query_ir into a formal C2 QueryRequest,
invokes the in-process QueryProvider, and projects rows plus call_id /
config.ref / scope_ref for D3 evidence reconciliation.

Providers are injected by the trusted host (or offline test harness). This
module never opens MySQL itself and never trusts client-supplied evidence.
"""
from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable
from typing import Any

from .errors import DeError

_CALL_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,191}$")
_ASSET_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")
_MAPPING_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_IRI_PATTERN = re.compile(r"^(urn:|https?://)[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+$")

_lock = threading.RLock()
_providers: Any | None = None
_evidence_factory: Callable[[dict[str, Any]], object] | None = None


def set_providers(
    providers: Any,
    evidence_factory: Callable[[dict[str, Any]], object],
) -> None:
    """Register the host-assembled AbcProviders and request evidence extractor."""
    if providers is None or not callable(evidence_factory):
        raise TypeError("providers and callable evidence_factory are required")
    for attr in ("a4", "c2_query", "c2_status", "authorize", "resolve_effective"):
        if not hasattr(providers, attr):
            raise TypeError(f"providers missing AbcProviders entry {attr}")
    with _lock:
        global _providers, _evidence_factory
        _providers = providers
        _evidence_factory = evidence_factory


def clear_providers() -> None:
    with _lock:
        global _providers, _evidence_factory
        _providers = None
        _evidence_factory = None


def providers_ready() -> bool:
    with _lock:
        return _providers is not None and _evidence_factory is not None


def get_providers() -> Any:
    with _lock:
        if _providers is None:
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                "AbcProviders are not assembled for D/E",
                stage="D2",
                detail={"reason": "abc_providers_unset"},
            )
        return _providers


def _evidence_for(ctx: dict[str, Any]) -> object:
    with _lock:
        factory = _evidence_factory
    if factory is None:
        raise DeError(
            "CAPABILITY_UNAVAILABLE",
            "AbcProviders evidence factory is not assembled for D/E",
            stage="D2",
            detail={"reason": "abc_evidence_unset"},
        )
    evidence = factory(ctx)
    if evidence is None:
        raise DeError(
            "AUTHORIZATION_DENIED",
            "Trusted request evidence is required for AbcProviders",
            stage="D1",
            detail={"reason": "missing_verified_evidence"},
        )
    return evidence


def _require_mapping(raw: Any, name: str) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        raise DeError(
            "INVALID_REQUEST",
            f"{name} must be a non-empty object",
            stage="D2",
            detail={"field": name},
        )
    return raw


def _require_token(value: Any, name: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise DeError(
            "INVALID_REQUEST",
            f"{name} is missing or invalid",
            stage="D2",
            detail={"field": name},
        )
    return value


def _optional_iri(value: Any, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 1024 or not _IRI_PATTERN.fullmatch(value):
        raise DeError(
            "INVALID_REQUEST",
            f"{name} must be an absolute IRI",
            stage="D2",
            detail={"field": name},
        )
    return value


def _optional_nonneg_int(value: Any, name: str, *, upper: int) -> int | None:
    if value is None:
        return None
    if type(value) is not int or isinstance(value, bool) or value < 0 or value >= upper:
        raise DeError(
            "INVALID_REQUEST",
            f"{name} must be an integer in range",
            stage="D2",
            detail={"field": name},
        )
    return value


def _call_id(ctx: dict[str, Any]) -> str:
    supplied = ctx.get("request_id")
    if isinstance(supplied, str) and _CALL_ID_PATTERN.fullmatch(supplied):
        return supplied
    return "call_" + uuid.uuid4().hex


def convert_query_ir(payload: dict[str, Any], ctx: dict[str, Any]) -> tuple[Any, Any]:
    """Map supported D/E query_ir into (RuntimeKey, Query). Reject all other shapes."""
    from cognitive_platform.domains.c_resources.c2_model import Query, RuntimeKey

    body = payload if isinstance(payload, dict) else {}
    ir = body.get("query_ir") if isinstance(body.get("query_ir"), dict) else body
    if not isinstance(ir, dict):
        raise DeError("INVALID_REQUEST", "query_ir must be an object", stage="D2")

    # Fail closed on legacy SQLite/mock shapes so they cannot silently hit AbcProviders.
    for forbidden in ("entity_type", "entity", "filters", "select", "joins", "sparql", "sql"):
        if forbidden in ir:
            raise DeError(
                "INVALID_REQUEST",
                "AbcProviders C2 only accepts ONE_HOP query_ir",
                stage="D2",
                detail={"rejected_field": forbidden},
            )

    shape = ir.get("shape", "ONE_HOP")
    if shape != "ONE_HOP":
        raise DeError(
            "INVALID_REQUEST",
            "unsupported query_ir shape for AbcProviders",
            stage="D2",
            detail={"shape": shape},
        )

    allowed = {
        "shape",
        "object_item",
        "field_item",
        "subject",
        "operation",
        "descending",
        "limit",
        "offset",
    }
    unknown = sorted(set(ir) - allowed)
    if unknown:
        raise DeError(
            "INVALID_REQUEST",
            "unsupported query_ir fields for AbcProviders",
            stage="D2",
            detail={"unknown_fields": unknown},
        )

    object_item = _require_token(ir.get("object_item"), "object_item", _TOKEN_PATTERN)
    field_item = ir.get("field_item")
    if field_item is not None:
        field_item = _require_token(field_item, "field_item", _TOKEN_PATTERN)
    subject = _optional_iri(ir.get("subject"), "subject")
    operation = ir.get("operation", "LIST")
    if operation not in ("LIST", "COUNT"):
        raise DeError("INVALID_REQUEST", "operation must be LIST or COUNT", stage="D2")
    descending = ir.get("descending", False)
    if type(descending) is not bool:
        raise DeError("INVALID_REQUEST", "descending must be a boolean", stage="D2")

    limit = ir.get("limit", ctx.get("limit"))
    if limit is None:
        raise DeError("INVALID_REQUEST", "limit is required for ONE_HOP queries", stage="D2")
    if type(limit) is not int or isinstance(limit, bool) or limit < 1 or limit >= 2**63:
        raise DeError("INVALID_REQUEST", "limit must be a positive integer", stage="D2")
    offset = _optional_nonneg_int(ir.get("offset", 0), "offset", upper=2**63)
    if offset is None:
        offset = 0

    key_raw = _require_mapping(body.get("runtime_key") or ctx.get("runtime_key"), "runtime_key")
    asset_id = _require_token(key_raw.get("asset_id"), "runtime_key.asset_id", _ASSET_ID_PATTERN)
    mapping_id = _require_token(key_raw.get("mapping_id"), "runtime_key.mapping_id", _MAPPING_ID_PATTERN)
    if set(key_raw) - {"asset_id", "mapping_id"}:
        raise DeError(
            "INVALID_REQUEST",
            "runtime_key only accepts asset_id and mapping_id",
            stage="D2",
            detail={"unknown_fields": sorted(set(key_raw) - {"asset_id", "mapping_id"})},
        )

    key = RuntimeKey(asset_id=asset_id, mapping_id=mapping_id)
    query = Query(
        object_item=object_item,
        field_item=field_item,
        subject=subject,
        operation=operation,
        descending=descending,
        limit=limit,
        offset=offset,
    )
    return key, query


def _map_term(term: Any) -> dict[str, Any]:
    out = {"type": term.type, "value": term.value}
    if getattr(term, "datatype", None):
        out["datatype"] = term.datatype
    if getattr(term, "language", None):
        out["language"] = term.language
    return out


def project_query_result(result: Any) -> dict[str, Any]:
    rows = []
    for row in result.rows:
        rows.append({
            "subject": _map_term(row["subject"]),
            "value": _map_term(row["value"]),
        })
    return {
        "rows": rows,
        "row_count": len(rows),
        "columns": ["subject", "value"],
        "raw_ref": f"abc-c2:{result.config.ref.key.asset_id}:{result.config.ref.revision}",
        "has_more": bool(result.has_more),
        "abc": {
            "call_id": result.call_id,
            "config_ref": {
                "asset_id": result.config.ref.key.asset_id,
                "mapping_id": result.config.ref.key.mapping_id,
                "revision": result.config.ref.revision,
                "digest": result.config.ref.digest,
            },
            "scope_ref": result.scope_ref,
            "status": result.status,
        },
    }


def _map_c2_error(exc: Exception) -> DeError:
    from cognitive_platform.domains.c_resources.c2_model import C2Error
    from cognitive_platform.shared.errors import AuthorizationDenied

    if isinstance(exc, AuthorizationDenied):
        return DeError(
            "AUTHORIZATION_DENIED",
            "AbcProviders denied the C2 request",
            stage="D2",
            detail={"provider": "abc", "reason": "authorization_denied"},
        )
    if isinstance(exc, C2Error):
        code = getattr(exc, "code", "") or "EXECUTION_ERROR"
        if code in {
            "QUERY_DENIED",
            "SCOPE_UNENFORCEABLE",
            "SCOPE_RESULT_MISMATCH",
        }:
            return DeError(
                "AUTHORIZATION_DENIED",
                f"AbcProviders C2 rejected the query ({code})",
                stage="D2",
                detail={"provider": "abc", "c2_code": code},
            )
        if code in {"CONFIG_NOT_ACTIVE", "DEPENDENCY_MISMATCH"}:
            return DeError(
                "VERSION_INCOMPATIBLE",
                f"AbcProviders C2 configuration is not usable ({code})",
                stage="D2",
                detail={"provider": "abc", "c2_code": code},
            )
        if code in {"INVALID_REQUEST", "UNSUPPORTED_QUERY"}:
            return DeError(
                "INVALID_REQUEST",
                f"AbcProviders C2 rejected the query shape ({code})",
                stage="D2",
                detail={"provider": "abc", "c2_code": code},
            )
        return DeError(
            "EXECUTION_ERROR",
            f"AbcProviders C2 failed ({code})",
            stage="D2",
            detail={"provider": "abc", "c2_code": code},
        )
    return DeError(
        "EXECUTION_ERROR",
        "AbcProviders C2 failed unexpectedly",
        stage="D2",
        detail={"provider": "abc"},
    )


class AbcC2Adapter:
    """In-process C2 adapter backed by AbcProviders.c2_query."""

    adapter_id = "c2-abc"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        from cognitive_platform.domains.c_resources.c2_model import QueryRequest

        providers = get_providers()
        evidence = _evidence_for(ctx)
        key, query = convert_query_ir(payload if isinstance(payload, dict) else {}, ctx)
        call_id = _call_id(ctx)
        try:
            status = providers.c2_status(evidence, key)
            if getattr(status, "status", None) != "ACTIVE":
                raise DeError(
                    "VERSION_INCOMPATIBLE",
                    "AbcProviders runtime configuration is not ACTIVE",
                    stage="D2",
                    detail={"provider": "abc", "status": getattr(status, "status", None)},
                )
            request = QueryRequest(config=status.ref, call_id=call_id, query=query)
            result = providers.c2_query.execute_semantic_query(evidence, request)
            if result.call_id != call_id or result.config.ref != request.config:
                raise DeError(
                    "VERSION_INCOMPATIBLE",
                    "AbcProviders C2 result does not match the issued request",
                    stage="D2",
                    detail={"provider": "abc", "reason": "dependency_mismatch"},
                )
            return project_query_result(result)
        except DeError:
            raise
        except Exception as exc:  # noqa: BLE001 — map provider errors; unexpected becomes EXECUTION_ERROR
            mapped = _map_c2_error(exc)
            if mapped.code == "EXECUTION_ERROR" and type(exc).__name__ not in {
                "C2Error",
                "AuthorizationDenied",
            }:
                raise mapped from exc
            raise mapped from exc
