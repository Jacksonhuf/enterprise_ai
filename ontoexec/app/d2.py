"""D2 能力路由。一次任务只跑一种主能力。"""
from __future__ import annotations

import time
from typing import Any

from . import resolver
from .adapters import (DocAdapter, GraphAdapter, MetricAdapter, RuleAdapter)
from .d1 import apply_obligations
from .errors import DeError


GRAPH = GraphAdapter()
METRIC = MetricAdapter()
RULE = RuleAdapter()
DOC = DocAdapter()

VERSIONS = {
    "RELATIONAL_SEMANTIC_QUERY": "1.0.0",
    "GRAPH_QUERY": "1.0.0",
    "DOCUMENT_RETRIEVAL": "1.0.0",
    "BASIC_METRIC": "1.0.0",
    "BASIC_RULE": "1.0.0",
}


def dispatch(resolved: dict[str, Any]) -> dict[str, Any]:
    env = resolved["envelope"]
    cap = env["capability_type"]
    payload = env.get("payload") or {}
    from .fg_context import authorization
    if authorization.get() is not None:
        from .fg_support import guard_capability
        guard_capability(cap, payload)
    correlation = env.get("correlation_context") or {}
    ctx = {
        "limit": resolved["limit"],
        "obligations": resolved.get("obligations"),
        "request_id": (
            correlation.get("request_id")
            if isinstance(correlation, dict)
            else None
        ),
    }
    payload, skipped = apply_obligations(payload, resolved.get("obligations") or [])

    t0 = time.perf_counter()
    step: dict[str, Any] = {"step": 1, "capability_type": cap}
    rules: list[dict[str, Any]] = []

    try:
        if cap == "RELATIONAL_SEMANTIC_QUERY":
            C2 = resolver.c2()
            out = C2.execute(payload, ctx)
            step["adapter"] = C2.adapter_id
            step["rows"] = out["row_count"]
            step["table"] = out.get("raw_ref")
            if out.get("has_more"):
                step["has_more"] = True
            if isinstance(out.get("abc"), dict):
                # Preserve INT-02 call_id / ConfigRef / scope_ref for D3 reconciliation.
                step["abc"] = out["abc"]
            data = {"rows": out["rows"], "row_count": out["row_count"], "columns": out["columns"]}
            if out.get("has_more"):
                data["has_more"] = True

        elif cap == "GRAPH_QUERY":
            out = GRAPH.execute(payload, ctx)
            step["adapter"] = GRAPH.adapter_id
            step["rows"] = out["row_count"]
            step["chain"] = out.get("chain")
            data = {"rows": out["rows"], "row_count": out["row_count"], "columns": out["columns"]}

        elif cap == "DOCUMENT_RETRIEVAL":
            out = DOC.execute(payload, ctx)
            step["adapter"] = DOC.adapter_id
            step["rows"] = out["row_count"]
            data = {"rows": out["rows"], "row_count": out["row_count"], "columns": out["columns"]}

        elif cap == "BASIC_METRIC":
            ref = payload.get("metric_ref")
            out = METRIC.compute(ref, payload, ctx)
            step["adapter"] = METRIC.adapter_id
            step["metric_ref"] = ref
            step["ref"] = ref
            rules.append({"id": ref, "version": "1.0.0", "inputs": payload, "result": out["value"]})
            data = {"value": out["value"], "detail": out.get("detail"),
                "row_count": out.get("row_count", 1), "rows": out.get("rows") or [],
                "reason": out.get("reason"), "missing": out.get("missing")}

        elif cap == "BASIC_RULE":
            ref = payload.get("rule_ref")
            out = RULE.evaluate(ref, payload.get("inputs") or {}, ctx)
            step["adapter"] = RULE.adapter_id
            step["rule_ref"] = ref
            step["ref"] = ref
            rules.append({"id": ref, "version": "1.0.0",
                          "inputs": payload.get("inputs") or {}, "result": out["value"]})
            data = {"value": out["value"], "detail": out.get("detail"),
                "row_count": out.get("row_count", 1), "rows": out.get("rows") or [],
                "reason": out.get("reason"), "missing": out.get("missing")}
        else:
            raise DeError("CAPABILITY_UNAVAILABLE", f"未实现的 Handler：{cap}")

    except DeError:
        raise
    except Exception:  # 后端异常统一归 EXECUTION_ERROR
        raise DeError("EXECUTION_ERROR", "下游执行失败", stage="D2",
                      detail={"adapter": step.get("adapter")})

    step["duration_ms"] = int((time.perf_counter() - t0) * 1000)
    step["ok"] = True
    if skipped:
        step["obligations_skipped"] = skipped

    # ---- 状态判定
    row_caps = ("RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL")
    row_count = data.get("row_count", 0)
    limit = int(ctx.get("limit", 100))
    truncated = cap in row_caps and (
        (row_count > 0 and row_count >= limit) or bool(data.get("has_more"))
    )
    if truncated:
        data["truncated"] = True
        step["truncated"] = True

    empty = (not truncated and row_count == 0
             and not data.get("value") and not data.get("detail"))
    if truncated:
        status = "PARTIAL"          # 结果被 limit 截断：有数据但不完整
    elif empty:
        status = "EMPTY"
    else:
        status = "SUCCESS"
    return {"status": status, "data": data, "steps": [step], "rules_applied": rules,
            "degraded": truncated}



