"""HTTP 适配器：对接真实 C2 与 G1。

用环境变量切换：
  DE_C2_MODE=mock|http      DE_C2_URL=http://host:port
  DE_G1_MODE=mock|http      DE_G1_URL=http://host:port

联调时只改环境变量，上层一行不动。
"""
from __future__ import annotations

from typing import Any

import httpx

from .errors import DeError


class HttpC2Adapter:
    """对接 U-06：C2.execute_semantic_query"""

    adapter_id = "c2-http"

    def __init__(self, base_url: str, timeout: float = 8.0):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        ir = payload.get("query_ir") or payload
        body = {
            "query_ir": ir,
            "limit": ctx.get("limit", 100),
            "runtime": ctx.get("runtime") or {},
            "principal_context": ctx.get("principal") or {},
        }
        try:
            r = httpx.post(f"{self.base}/c2/v1/semantic-query", json=body, timeout=self.timeout)
        except httpx.HTTPError as e:
            raise DeError("EXECUTION_ERROR", f"C2 不可达：{e}", stage="D2",
                          detail={"adapter": self.adapter_id, "url": self.base})
        if r.status_code >= 500:
            raise DeError("EXECUTION_ERROR", f"C2 返回 {r.status_code}", stage="D2",
                          detail={"body": r.text[:200]})
        data = r.json()
        if r.status_code >= 400 or data.get("status") == "FAILED":
            err = (data.get("error") or {}) if isinstance(data, dict) else {}
            code = err.get("code") if err.get("code") in (
                "INVALID_REQUEST", "CAPABILITY_UNAVAILABLE", "RESOURCE_LIMIT_EXCEEDED",
                "EXECUTION_ERROR") else "EXECUTION_ERROR"
            raise DeError(code, err.get("message") or f"C2 返回 {r.status_code}", stage="D2")
        return {
            "rows": data.get("rows") or [],
            "row_count": data.get("row_count", len(data.get("rows") or [])),
            "columns": data.get("columns") or [],
            "raw_ref": (data.get("meta") or {}).get("generated", {}).get("sparql_digest", "c2"),
            "duration_ms": (data.get("meta") or {}).get("duration_ms", 0),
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
            r = httpx.post(f"{self.base}/g/v1/decide", json=body, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            # 授权服务不可用时默认拒绝（fail-closed）
            return {"decision": "DENY", "reason": f"G1 不可达：{e}"}
