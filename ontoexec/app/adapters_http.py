"""HTTP 适配器：对接真实 C2 与 G1。

用环境变量切换：
  DE_C2_MODE=mock|http      DE_C2_URL=http://host:port
  DE_G1_MODE=mock|http      DE_G1_URL=http://host:port

联调时只改环境变量，上层一行不动。
"""
from __future__ import annotations

import math
import re
import uuid
from typing import Any

import httpx

from . import contracts
from .errors import DeError

MAX_C2_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_G1_RESPONSE_BYTES = 64 * 1024
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _request_id(source: dict[str, Any]) -> str:
    supplied = source.get("request_id")
    if isinstance(supplied, str) and _REQUEST_ID_PATTERN.fullmatch(supplied):
        return supplied
    return "request_" + uuid.uuid4().hex


class HttpC2Adapter:
    """对接 U-06：C2.execute_semantic_query"""

    adapter_id = "c2-http"

    def __init__(self, base_url: str, timeout: float = 8.0):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        ir = dict(payload.get("query_ir") or payload)
        asset = ctx.get("asset") or {}
        config_ref = asset.get("config_ref") or {}
        if asset.get("from_a4"):
            from .c2_inproc import _intent, is_projection, projection_spec, query_spec

            src, wrapped = _intent(payload)
            if "config" in wrapped and wrapped["config"] != config_ref:
                raise DeError("VERSION_INCOMPATIBLE", "请求配置与 A4 不符", stage="D2")
            limit = ctx.get("limit", 100)
            if is_projection(src):
                query = projection_spec(src, limit)
            else:
                query = query_spec(payload)
                query["limit"] = min(limit, query["limit"]) if query["operation"] == "LIST" else None
            ir = {"query": query}
        if "config" not in ir and config_ref.get("key"):
            ir["config"] = {
                "key": config_ref.get("key"),
                "revision": config_ref.get("revision"),
                "digest": config_ref.get("digest"),
            }
        call_id = str(ctx.get("call_id") or "d2-call")
        call_id = re.sub(r"[^A-Za-z0-9._-]", "-", call_id)[:128]
        ir.setdefault("call_id", call_id)
        timeout = self.timeout
        requested_timeout = ctx.get("timeout_ms")
        if type(requested_timeout) is int:
            timeout = max(0.1, min(requested_timeout / 1000, 30.0))
        headers = {
            "X-Request-ID": _request_id(ctx),
            **(ctx.get("auth_headers") if isinstance(ctx.get("auth_headers"), dict) else {}),
        }
        try:
            from .module_trace import current_trace_id

            if current_trace_id():
                headers.setdefault("X-Trace-ID", current_trace_id())
        except ImportError:
            pass
        body = {
            "query_ir": ir,
            "limit": ctx.get("limit", 100),
            "runtime": ctx.get("runtime") or {},
            "principal_context": ctx.get("principal") or {},
        }
        try:
            r = httpx.post(
                f"{self.base}/c2/v1/semantic-query",
                json=body,
                timeout=timeout,
                headers=headers,
            )
        except httpx.TimeoutException as e:
            raise DeError(
                "EXECUTION_TIMEOUT",
                "C2 请求超时",
                stage="D2",
                detail={"adapter": self.adapter_id},
            ) from e
        except httpx.HTTPError as e:
            raise DeError(
                "EXECUTION_ERROR",
                "C2 不可达",
                stage="D2",
                detail={"adapter": self.adapter_id},
            ) from e
        if r.status_code == 504:
            raise DeError(
                "EXECUTION_TIMEOUT",
                "C2 请求超时",
                stage="D2",
                detail={"adapter": self.adapter_id, "status": r.status_code},
            )
        if r.status_code >= 500:
            raise DeError(
                "EXECUTION_ERROR",
                f"C2 返回 {r.status_code}",
                stage="D2",
                detail={"adapter": self.adapter_id, "status": r.status_code},
            )
        if not 200 <= r.status_code < 300:
            if r.status_code == 409 and len(r.content) <= 1024:
                try:
                    reason = r.json()["error"]["code"]
                except (ValueError, TypeError, KeyError):
                    reason = None
                if reason in ("CURSOR_STALE", "COVERAGE_REQUIRED"):
                    from .c2_inproc import page_conflict
                    raise page_conflict(reason)
            known_rejections = {
                400: ("INVALID_REQUEST", "C2 不接受该查询参数"),
                401: ("AUTHENTICATION_REQUIRED", "C2 未能验证当前身份"),
                403: ("AUTHORIZATION_DENIED", "C2 未授权此查询范围"),
                409: ("VERSION_INCOMPATIBLE", "C2 版本、范围或基数发生冲突"),
                429: ("RESOURCE_LIMIT_EXCEEDED", "C2 查询超过资源限制"),
            }
            if r.status_code in known_rejections:
                code, message = known_rejections[r.status_code]
                raise DeError(code, message, stage="D2", detail={"adapter": self.adapter_id})
            raise DeError(
                "EXECUTION_ERROR",
                f"C2 返回 {r.status_code}",
                stage="D2",
                detail={"adapter": self.adapter_id, "status": r.status_code},
            )
        if len(r.content) > MAX_C2_RESPONSE_BYTES:
            raise DeError(
                "EXECUTION_ERROR",
                "C2 响应过大",
                stage="D2",
                detail={"adapter": self.adapter_id},
            )
        try:
            data = r.json()
        except ValueError as e:
            raise DeError(
                "EXECUTION_ERROR",
                "C2 响应格式无效",
                stage="D2",
                detail={"adapter": self.adapter_id},
            ) from e
        if not isinstance(data, dict):
            raise DeError(
                "EXECUTION_ERROR",
                "C2 响应格式无效",
                stage="D2",
                detail={"adapter": self.adapter_id},
            )
        if r.status_code >= 400 or data.get("status") == "FAILED":
            err_value = data.get("error")
            err = err_value if isinstance(err_value, dict) else {}
            code = err.get("code") if err.get("code") in (
                "INVALID_REQUEST", "CAPABILITY_UNAVAILABLE", "RESOURCE_LIMIT_EXCEEDED",
                "EXECUTION_ERROR", "EXECUTION_TIMEOUT") else "EXECUTION_ERROR"
            message = err.get("message")
            if not isinstance(message, str) or not message:
                message = f"C2 返回 {r.status_code}"
            raise DeError(code, message[:512], stage="D2")
        rows = data.get("rows", [])
        row_count = data.get("row_count", len(rows) if isinstance(rows, list) else None)
        columns = data.get("columns", [])
        meta = data.get("meta", {})
        if (
            not isinstance(rows, list)
            or any(not isinstance(row, dict) for row in rows)
            or type(row_count) is not int
            or row_count < 0
            or row_count != len(rows)
            or not isinstance(columns, list)
            or not isinstance(meta, dict)
        ):
            raise DeError(
                "EXECUTION_ERROR",
                "C2 响应格式无效",
                stage="D2",
                detail={"adapter": self.adapter_id},
            )
        duration_ms = meta.get("duration_ms", 0)
        if (
            isinstance(duration_ms, bool)
            or not isinstance(duration_ms, (int, float))
            or not math.isfinite(duration_ms)
            or duration_ms < 0
        ):
            duration_ms = 0
        generated = meta.get("generated") or {}
        digest = generated.get("sparql_digest") if isinstance(generated, dict) else None
        submitted_digest = generated.get("submitted_sparql_digest") if isinstance(generated, dict) else None
        config = meta.get("config") if isinstance(meta.get("config"), dict) else {}
        has_more = meta.get("has_more")
        scope_ref = meta.get("scope_ref")
        mapping_revision = meta.get("mapping_revision")
        if type(mapping_revision) is not int or mapping_revision < 1 or mapping_revision >= 2**63:
            mapping_revision = None
        if "config" in ir and (
            config != ir["config"]
            or meta.get("call_id") != ir["call_id"]
            or type(has_more) is not bool
            or not isinstance(scope_ref, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,191}", scope_ref)
        ):
            raise DeError("EXECUTION_ERROR", "C2 执行回执与请求不匹配", stage="D2",
                          detail={"adapter": self.adapter_id})
        key = config.get("key") if isinstance(config.get("key"), dict) else {}
        page = {}
        if isinstance(ir.get("query"), dict) and "query_version" in ir["query"]:
            from .c2_inproc import verified_page

            if (not mapping_revision or meta.get("model") != {
                    "version": asset.get("version"), "digest": asset.get("digest"),
                    "activation_revision": asset.get("activation_revision")}):
                raise DeError("VERSION_INCOMPATIBLE", "A4 与 C2 模型版本不一致", stage="D2")
            page = verified_page(ir["query"], meta, rows, columns)
        config_ref = (f"{key.get('asset_id', '')}/{key.get('mapping_id', '')}"
                      f"@{config.get('revision', '')}" if key else None)
        return {
            "rows": rows,
            "row_count": row_count,
            "columns": columns,
            "raw_ref": digest if isinstance(digest, str) and digest else "c2",
            "duration_ms": duration_ms,
            "c2": {
                "call_id": meta.get("call_id") if "config" in ir else ir.get("call_id"),
                **({"reads": meta["reads"]} if "reads" in meta else {}),
                **page,
                "config_ref": config_ref,
                "config": config or None,
                "scope_ref": scope_ref,
                "mapping_revision": mapping_revision,
                "has_more": bool(has_more),
                "submitted_sparql_digest": submitted_digest if isinstance(submitted_digest, str) else None,
            },
        }


class HttpAuthAdapter:
    """对接 U-07：G1.decide"""

    adapter_id = "g1-http"

    def __init__(self, base_url: str, timeout: float = 4.0):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def decide(self, principal: dict[str, Any], resource: dict[str, Any],
               action: str, context: dict[str, Any]) -> dict[str, Any]:
        body = {"principal": principal, "resource": resource,
                "action": action, "context": context}
        try:
            r = httpx.post(
                f"{self.base}/g/v1/decide",
                json=body,
                timeout=self.timeout,
                headers={"X-Request-ID": _request_id(context)},
            )
            if not 200 <= r.status_code < 300:
                return {"decision": "DENY", "reason": "G1 返回非成功状态，默认拒绝"}
            r.raise_for_status()
            if len(r.content) > MAX_G1_RESPONSE_BYTES:
                raise ValueError("decision response too large")
            decision = r.json()
            if not isinstance(decision, dict):
                raise ValueError("invalid decision response")
            contracts.validate("g1_decision.schema.json", decision, stage="D2")
            choice = decision.get("decision")
            if choice not in ("ALLOW", "DENY"):
                raise ValueError("invalid decision")
            obligations = decision.get("obligations")
            if obligations is not None and not isinstance(obligations, list):
                raise ValueError("invalid obligations")
            if choice == "DENY":
                return {"decision": "DENY", "reason": "G1 返回拒绝"}
            return decision
        except (httpx.HTTPError, ValueError, DeError):
            # 授权服务不可用时默认拒绝（fail-closed）
            return {"decision": "DENY", "reason": "G1 不可达，默认拒绝"}
