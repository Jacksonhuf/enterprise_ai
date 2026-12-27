"""D2 能力路由。一次任务只跑一种主能力。"""
from __future__ import annotations

import time
from typing import Any

from . import b2_execution, metric_facts, resolver
from .adapters import DocAdapter, MetricAdapter, RuleAdapter
from .b2_binding import check_handler
from .d1 import apply_obligations
from .errors import DeError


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


def _inproc_evidence(resolved: dict[str, Any]) -> Any | None:
    """正式进程内 C2 使用的受信 evidence；由宿主注入，不允许来自客户端。"""
    from . import c2_inproc
    return c2_inproc.evidence_var.get()


def dispatch(resolved: dict[str, Any]) -> dict[str, Any]:
    env = resolved["envelope"]
    cap = env["capability_type"]
    payload = env.get("payload") or {}
    from .fg_context import authorization
    auth = authorization.get()
    if authorization.get() is not None:
        from .fg_support import guard_capability
        guard_capability(cap, payload)
    correlation = env.get("correlation_context") or {}
    ctx = {
        "limit": resolved["limit"],
        "timeout_ms": resolved.get("timeout_ms", 5000),
        "obligations": resolved.get("obligations"),
        "principal": env.get("principal_context") or {},
        "auth_headers": (
            {
                key: auth.headers[key]
                for key in ("Authorization", "X-Delegation-Token", "X-Request-ID")
                if isinstance(auth.headers.get(key), str) and auth.headers[key]
            }
            if auth is not None and isinstance(getattr(auth, "headers", None), dict)
            else {}
        ),
        "request_id": (
            correlation.get("request_id")
            if isinstance(correlation, dict)
            else None
        ),
        "asset": resolved.get("asset") or {},
        "call_id": f"{env.get('task_id')}:d2:1",
        "evidence": _inproc_evidence(resolved),
    }
    if cap == "GRAPH_QUERY" and ctx["obligations"]:
        raise DeError("AUTHORIZATION_DENIED", "Graph traversal cannot apply row obligations", stage="D2")
    if ctx["obligations"] and (ctx["asset"].get("reviewed_task") or
                               cap == "RELATIONAL_SEMANTIC_QUERY" and ctx["asset"].get("config_ref")):
        raise DeError("AUTHORIZATION_DENIED", "当前正式入口无法落实附加行约束", stage="D2")
    payload, skipped = apply_obligations(payload, resolved.get("obligations") or [])
    asset = ctx["asset"]
    if asset.get("handler_ref") in (b2_execution.RULE, b2_execution.METRIC):
        return b2_execution.execute(resolved)
    if asset.get("handler_ref") == metric_facts.HANDLER:
        return metric_facts.execute(resolved)
    if asset.get("kind") in ("B2_METRIC", "B2_RULE"):
        check_handler({**env, "payload": payload}, asset.get("b2_object_id"), asset.get("handler_ref"))

    t0 = time.perf_counter()
    step: dict[str, Any] = {"step": 1, "capability_type": cap}
    rules: list[dict[str, Any]] = []

    try:
        if cap == "RELATIONAL_SEMANTIC_QUERY":
            C2 = resolver.c2()
            from .c2_inproc import is_collection
            if is_collection(payload) and not asset.get("from_a4"):
                raise DeError("CAPABILITY_UNAVAILABLE", "集合查询需要 A4 正式语义配置", stage="D2")
            if asset.get("from_a4") and (C2.adapter_id == "c2" or not asset.get("config_ref")):
                raise DeError("CAPABILITY_UNAVAILABLE", "正式查询需要已绑定的 C2", stage="D2")
            out = C2.execute(payload, ctx)
            step["adapter"] = C2.adapter_id
            step["rows"] = out["row_count"]
            step["table"] = out.get("raw_ref")
            columns = [
                col["name"] if isinstance(col, dict) and isinstance(col.get("name"), str) else col
                for col in out["columns"]
            ]
            data = {"rows": out["rows"], "row_count": out["row_count"], "columns": columns,
                    "c2": out.get("c2")}

        elif cap == "GRAPH_QUERY":
            adapter = resolver.graph()
            if asset.get("from_a4") and adapter.adapter_id != "c1-graph-http":
                raise DeError("CAPABILITY_UNAVAILABLE", "正式图查询需要 C1", stage="D2")
            step["adapter"] = adapter.adapter_id
            out = adapter.execute(payload, ctx)
            step["rows"] = out["row_count"]
            data = {"rows": out["rows"], "row_count": out["row_count"], "columns": out["columns"]}
            if "c1_graph" in out:
                graph = out["c1_graph"]
                data["c1_graph"] = graph
                step["c1_graph"] = {key: graph[key] for key in ("key", "proof", "observed_at", "complete")}
            else:
                step["chain"] = out.get("chain")

        elif cap == "DOCUMENT_RETRIEVAL":
            out = DOC.execute(payload, ctx)
            step["adapter"] = DOC.adapter_id
            step["rows"] = out["row_count"]
            data = {"rows": out["rows"], "row_count": out["row_count"], "columns": out["columns"]}

        elif cap == "BASIC_METRIC":
            ref = payload.get("metric_ref") or ctx.get("asset", {}).get("handler_ref")
            out = METRIC.compute(ref, payload, ctx)
            step["adapter"] = METRIC.adapter_id
            step["metric_ref"] = ref
            step["ref"] = ref
            rules.append({"id": ref, "version": "1.0.0", "inputs": payload, "result": out["value"]})
            data = {"value": out["value"], "detail": out.get("detail"),
                "row_count": out.get("row_count", 1), "rows": out.get("rows") or [],
                "reason": out.get("reason"), "missing": out.get("missing")}
            for key in ("gap", "demand", "available", "summary"):
                if key in out:
                    data[key] = out[key]

        elif cap == "BASIC_RULE":
            ref = payload.get("rule_ref") or ctx.get("asset", {}).get("handler_ref")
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
    if step["duration_ms"] > ctx["timeout_ms"]:
        raise DeError("EXECUTION_TIMEOUT", "执行超时", stage="D2")
    step["ok"] = True
    if skipped:
        step["obligations_skipped"] = skipped

    # ---- 状态判定
    row_caps = ("RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL")
    row_count = data.get("row_count", 0)
    limit = int(ctx.get("limit", 100))
    c2_receipt = data.get("c2")
    if "c1_graph" in data:
        truncated = False  # C1 provides a complete bounded traversal or the call fails.
    elif isinstance(c2_receipt, dict) and c2_receipt.get("config") is not None:
        # The governed provider fetches an extra row to determine completeness.
        # A page exactly at the row limit can still be complete.
        truncated = c2_receipt.get("has_more") is True
    else:
        truncated = cap in row_caps and row_count > 0 and row_count >= limit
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
            "degraded": truncated, "c2": data.get("c2") if isinstance(data, dict) else None}


