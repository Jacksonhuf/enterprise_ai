"""正式进程内 C2 适配器（#391 / #240）。

宿主（同一个服务进程）通过 ``configure(providers)`` 注入 A/B/C 的 ``AbcProviders``；
D/E 在 ``DE_C2_MODE=inproc`` 时用本适配器执行受控语义查询，不再走 HTTP 或 Mock。

边界：
  * D/E 负责把受支持的 query_ir 转成 C2 ``QueryRequest``；
  * ACTIVE ``ConfigRef``、``call_id``、``scope_ref`` 都来自受信提供方与本机执行号；
  * 旧请求保持一跳，结构化列投影通过 C2 的受控组合入口读取。
"""
from __future__ import annotations

from contextvars import ContextVar
from contextlib import contextmanager
from hashlib import sha256
import json
import re
from typing import Any

from .errors import DeError

_PROVIDERS: Any | None = None
evidence_var: ContextVar[Any | None] = ContextVar("de_c2_evidence", default=None)


_delegated = None


def configure(providers: Any, *, evidence_for=None) -> None:
    """由宿主在启动装配时调用一次。"""
    global _PROVIDERS, _delegated
    if providers is None:
        raise ValueError("providers 不能为空")
    _PROVIDERS = providers
    _delegated = evidence_for


def configured() -> Any | None:
    return _PROVIDERS


def reset() -> None:
    global _PROVIDERS, _delegated
    _PROVIDERS = None
    _delegated = None


@contextmanager
def delegated(auth):
    """The host verifies delegation against the already authenticated F/G context."""
    if _delegated is None:
        yield
        return
    try:
        evidence = _delegated(auth)
    except Exception:
        evidence = None
    if not evidence:
        raise DeError("AUTHORIZATION_DENIED", "无法核对本次用户与应用委托")
    token = evidence_var.set(evidence)
    try:
        yield
    finally:
        evidence_var.reset(token)



def _require(ok):
    if not ok:
        raise DeError("INVALID_REQUEST", "查询字段、类型或条件不受支持", stage="D2")


def _intent(payload):
    _require(isinstance(payload, dict))
    if "query_ir" in payload:
        _require(set(payload) == {"query_ir"})
        payload = payload["query_ir"]
    _require(isinstance(payload, dict))
    if "query" in payload:
        _require(not set(payload).difference({"query", "call_id", "config"}))
        _require(isinstance(payload["query"], dict))
        return payload["query"], payload
    return payload, {}


def query_spec(payload: dict[str, Any]) -> dict[str, Any]:
    src, _ = _intent(payload)
    _require(not set(src).difference({"object_item", "entity_type", "field_item", "select", "subject",
                                     "operation", "descending", "limit", "offset"}))
    _require(("object_item" in src) != ("entity_type" in src))
    obj = src.get("object_item", src.get("entity_type"))
    field = src.get("field_item")
    if "select" in src:
        selected = src["select"]
        _require(isinstance(selected, list) and len(selected) == 1 and "field_item" not in src)
        field = selected[0]
    op = src.get("operation", "LIST")
    _require(isinstance(op, str) and op.upper() in ("LIST", "COUNT"))
    count = op.upper() == "COUNT"
    limit = src.get("limit", None if count else 100)
    offset = src.get("offset", 0)
    descending = src.get("descending", False)
    _require(type(offset) is int and offset >= 0 and type(descending) is bool)
    _require(isinstance(obj, str) and obj and (field is None or isinstance(field, str) and field))
    _require(src.get("subject") is None or isinstance(src["subject"], str))
    if count:
        _require(field is None and (limit is None or type(limit) is int and limit > 0)
                 and not offset and not descending)
    else:
        _require(type(limit) is int and limit > 0)
    return dict(object_item=obj, field_item=field, subject=src.get("subject"),
                operation=op.upper(), descending=descending, limit=limit, offset=offset)


def is_collection(payload):
    ir = payload.get("query_ir", payload) if isinstance(payload, dict) else None
    src = ir.get("query", ir) if isinstance(ir, dict) else None
    return isinstance(src, dict) and "query_version" in src


def is_projection(src):
    return "query_version" in src or (isinstance(src.get("select"), list)
                                      and any(isinstance(c, dict) for c in src["select"]))


def projection_spec(src, maximum):
    size = src.get("limit", 100 if "query_version" in src else maximum)
    _require(type(size) is int and size > 0)
    if "query_version" in src:
        _require(type(src["query_version"]) is int and src["query_version"] == 2 and size <= 1000)
    return dict(src, limit=min(size, maximum))


def verified_page(query, meta, rows, columns):
    """Both transports must prove the requested v2 shape, even for an empty result."""
    if "query_version" not in query:
        return {}

    def negative(node):
        return bool(node) and (node["op"] == "NOT_EXISTS" or negative(node.get("where"))
                               or any(negative(c) for c in node.get("conditions", [])))

    error = DeError("EXECUTION_ERROR", "集合查询缺少一致的分页或覆盖证据", stage="D2")
    page = meta.get("page")
    if not isinstance(page, dict):
        raise error
    total, more = page.get("total"), meta.get("has_more")
    complete = page.get("coverage") == "COMPLETE"
    cursor = page.get("next_cursor")
    raw = json.dumps(query, sort_keys=True, separators=(",", ":")).encode()
    if (page.get("query_version") != 2 or page.get("query_digest") != sha256(raw).hexdigest()
            or page.get("grain") != ("PATH" if query.get("expand") else "SUBJECT")
            or type(total) is not int or total < 0 or type(more) is not bool
            or page.get("coverage") not in ("COMPLETE", "AUTHORIZED_ONLY")
            or not isinstance(meta.get("reads"), list) or not meta["reads"]
            or not complete and negative(query.get("where"))):
        raise error
    for read in meta["reads"]:
        if (not isinstance(read, dict) or not read.get("call_id") or not read.get("scope_ref")
                or not re.fullmatch(r"[0-9a-f]{64}", str(read.get("query_digest")))):
            raise error
    for key in ("batch_digest", "coverage_digest"):
        value = page.get(key)
        if (complete and (not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value))
                or not complete and value is not None):
            raise error
    if query.get("operation") == "COUNT":
        if columns != ["count"] or rows != [{"count": str(total)}] or more or cursor is not None:
            raise error
    else:
        path = (query.get("expand") or {}).get("path", [])
        keys = ["subject", *(f"related_{i + 1}" for i in range(len(path)))]
        expected = keys + [field["name"] for field in query.get("select", [])]
        if columns != expected or any(set(row) != set(expected) or any(
                not isinstance(row[k], str) or not row[k] for k in keys) for row in rows):
            raise error
        identities = [tuple(row[k] for k in keys) for row in rows]
        if identities != sorted(set(identities), reverse=query.get("descending", False)):
            raise error
        offset = int((query.get("cursor") or "0").split(".")[0])
        end = offset + len(rows)
        if (len(rows) > query["limit"] or end > total or (end < total) != more
                or more and (not rows or not isinstance(cursor, str)
                             or not re.fullmatch(str(end) + r"\.[a-f0-9]{64}", cursor))
                or not more and cursor is not None):
            raise error
    return {"page": page}


def page_conflict(code):
    message = "续页依据已变化，请重新查询" if code == "CURSOR_STALE" else "缺少一致批次或完整登记证据"
    return DeError("VERSION_INCOMPATIBLE", message, stage="D2", detail={"reason": code})


def _failure(exc):
    code = getattr(exc, "code", "")
    if type(exc).__name__ == "AuthorizationDenied" or code in (
            "QUERY_DENIED", "SCOPE_UNENFORCEABLE", "SCOPE_RESULT_MISMATCH"):
        raise DeError("AUTHORIZATION_DENIED", "语义查询范围未获授权", stage="D2") from None
    if isinstance(exc, ValueError) or code in ("QUERY_TERM_UNSUPPORTED", "QUERY_SHAPE_UNSUPPORTED", "INVALID_INPUT"):
        _require(False)
    if code in ("PAGE_LIMIT", "RESULT_BYTES_LIMIT", "RESULT_LIMIT"):
        raise DeError("RESOURCE_LIMIT_EXCEEDED", "读取超过完整查询预算", stage="D2") from None
    if code in ("QUERY_TIMEOUT", "ONTOP_TIMEOUT"):
        raise DeError("EXECUTION_TIMEOUT", "语义查询超时", stage="D2") from None
    if code in ("CURSOR_STALE", "COVERAGE_REQUIRED"):
        raise page_conflict(code) from None
    if code in ("CONFIG_NOT_ACTIVE", "DEPENDENCY_CHANGED", "AMBIGUOUS_CARDINALITY"):
        raise DeError("VERSION_INCOMPATIBLE", "配置、依赖或单值基数不一致", stage="D2") from None
    raise DeError("CAPABILITY_UNAVAILABLE", "受控语义查询不可用", stage="D2") from None


class InProcC2Adapter:
    adapter_id = "c2:inproc"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        providers = _PROVIDERS
        if providers is None:
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                "进程内 C2 未装配：宿主需在启动时调用 c2_inproc.configure(providers)",
                stage="D2",
            )

        evidence = ctx.get("evidence")
        if evidence is None:
            raise DeError(
                "AUTHORIZATION_DENIED",
                "进程内 C2 需要受信 evidence（由网关校验后注入）",
                stage="D2",
            )

        asset = ctx.get("asset") or {}
        asset_id = str(asset.get("id") or "")
        mapping_id = str(asset.get("mapping_version") or "")
        call_id = str(ctx.get("call_id") or "")

        try:
            from cognitive_platform.domains.c_resources.c2_model import (
                Query, QueryRequest, RuntimeKey,
            )
        except Exception as exc:  # noqa: BLE001
            raise DeError(
                "CAPABILITY_UNAVAILABLE",
                f"进程内 C2 需要 A/B/C 的 c2_model（{type(exc).__name__}）",
                stage="D2",
            ) from exc

        try:
            key = RuntimeKey(asset_id=asset_id, mapping_id=mapping_id)
        except Exception as exc:  # noqa: BLE001
            raise DeError(
                "INVALID_REQUEST",
                "无法构造 C2 RuntimeKey：需要 32 位资产 ID 与合法 mapping_id",
                stage="D2",
                detail={"asset_id": asset_id, "mapping_id": mapping_id},
            ) from exc

        # Only the active provider config and server-generated call ID are authoritative.
        try:
            status = providers.c2_status(evidence, key)
            if getattr(status, "status", None) != "ACTIVE":
                raise DeError("CAPABILITY_UNAVAILABLE", "C2 配置未激活", stage="D2")
            ref = status.ref.model_dump(mode="json")
            src, wrapped = _intent(payload)
            for expected in (asset.get("config_ref"), wrapped.get("config")):
                if expected is not None and expected != ref:
                    raise DeError("VERSION_INCOMPATIBLE", "查询配置与生效版本不一致", stage="D2")
            if "call_id" in wrapped:
                _require(isinstance(wrapped["call_id"], str) and 0 < len(wrapped["call_id"]) <= 192)
            deps = getattr(status, "dependencies", None)
            if deps and (asset.get("digest") != deps.model_digest
                         or asset.get("version") != deps.model_version
                         or asset.get("activation_revision") != deps.lifecycle_revision):
                raise DeError("VERSION_INCOMPATIBLE", "A4 与 C2 模型版本不一致", stage="D2")
            maximum = ctx.get("limit") or 100
            receipt = dict(call_id=call_id, config=ref, config_ref=str(status.ref))
            if deps:
                receipt["mapping_revision"] = deps.mapping_revision
            if is_projection(src):
                _require(bool(asset.get("config_ref")))
                intent = projection_spec(src, maximum)
                result = providers.c2_query.execute_projection(evidence, status.ref, call_id, intent,
                                                               ctx.get("timeout_ms", 5000) / 1000)
                rows, columns = result["rows"], result["columns"]
                receipt.update(scope_ref=result["scope_ref"], has_more=result["has_more"], reads=result["reads"])
                receipt.update(verified_page(intent, result, rows, columns))
            else:
                spec = query_spec(payload)
                if spec["operation"] == "LIST":
                    spec["limit"] = min(spec["limit"], maximum)
                else:
                    spec["limit"] = None  # COUNT returns a single row, C2 forbids pagination.
                request = QueryRequest(config=status.ref, call_id=call_id, query=Query(**spec))
                result = providers.c2_query.execute_semantic_query(evidence, request)
                if deps and (result.config != status or result.call_id != call_id or not result.scope_ref):
                    raise DeError("VERSION_INCOMPATIBLE", "读取回执不一致", stage="D2")
                rows = [{k: getattr(v, "value", v) for k, v in row.items()} for row in result.rows]
                columns = list(rows[0]) if rows else []
                receipt.update(scope_ref=result.scope_ref, has_more=result.has_more,
                               query_digest=getattr(result, "submitted_sparql_digest", None))
            return dict(rows=rows, row_count=len(rows), columns=[{"name": name} for name in columns],
                        raw_ref=f"c2:{call_id}", c2=receipt)
        except DeError:
            raise
        except Exception as exc:
            _failure(exc)
