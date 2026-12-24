"""适配器：C2(模拟) / Graph / Metric / Rule / Doc / Auth / Audit。

真实环境里 C2 由 SHJ 提供；这里用同一份 query_ir 直接查 SQLite，
返回结构严格对齐 U-06，将来只换 Adapter，不动上层。
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any

from . import capabilities_ext, scenario
from .config import DATA_DIR
from .errors import DeError
from .fg_json_store import dumps_json, read_json
from .replenishment_service import GOVERNED_RULE_REF, LEGACY_RULE_REF, NETTED_RULE_REF, REPLENISHMENT_RULE_REFS

OPS = {
    "eq": "=", "ne": "!=", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=",
}
_audit_lock = threading.RLock()


# ---------------------------------------------------------------- C2（模拟）
def internal_c2() -> "MockC2Adapter":
    """指标/规则/场景内部取数用的 C2。

    只允许 mock 模式；正式模式（DE_C2_MODE=http）必须走真实 C2/映射，
    绝不允许悄悄回退到 Mock —— 否则正式环境会拿着演示数据出结论。
    """
    from .errors import DeError
    from .resolver import _mode

    if _mode("DE_C2_MODE") != "mock":
        raise DeError(
            "EXECUTION_ERROR",
            "正式模式禁止 Mock 回退：该能力需要真实 C2 映射（A5/C2），当前实现仅供 mock 模式",
            stage="D2",
            detail={"mode": _mode("DE_C2_MODE"),
                    "hint": "接入真实 C2 或在联调环境使用 DE_C2_MODE=mock"},
        )
    return MockC2Adapter()


def configured_c2() -> Any:
    """Resolve the configured C2 adapter without allowing an implicit mock fallback."""
    from . import resolver

    return resolver.c2()


class MockC2Adapter:
    adapter_id = "c2"
    version = "mock-1.0.0"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        ir = payload.get("query_ir") or payload
        entity = ir.get("entity_type") or ir.get("entity")
        if not entity:
            raise DeError("INVALID_REQUEST", "query_ir 缺少 entity_type", stage="D2")
        table = scenario.table_of(entity)
        cols = scenario.columns_of(entity)
        if not cols:
            raise DeError("INVALID_REQUEST", f"实体 {entity} 没有映射", stage="D2")

        where: list[str] = []
        params: list[Any] = []
        for f in ir.get("filters") or []:
            prop, op, val = f.get("property"), f.get("operator", "eq"), f.get("value")
            col = cols.get(prop)
            if not col:
                raise DeError("INVALID_REQUEST", f"属性未映射：{prop}", stage="D2",
                              detail={"entity": entity, "property": prop})
            if op == "in":
                if not isinstance(val, list) or not val:
                    raise DeError("INVALID_REQUEST", "in 操作符需要非空数组", stage="D2")
                where.append(f"{col} IN ({','.join('?' * len(val))})")
                params.extend(val)
            elif op in OPS:
                where.append(f"{col} {OPS[op]} ?")
                params.append(val)
            else:
                raise DeError("INVALID_REQUEST", f"不支持的操作符：{op}", stage="D2")

        select = [cols[p] for p in (ir.get("select") or []) if p in cols] or list(cols.values())
        sql = f"SELECT {','.join(select)} FROM {table}"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " LIMIT ?"
        limit = int(ctx.get("limit", 100))
        if limit < 1:
            raise DeError("INVALID_REQUEST", "limit 必须为正整数", stage="D2")
        params.append(min(limit, 1000))

        t0 = time.perf_counter()
        with scenario.transaction() as c:
            rows = [dict(r) for r in c.execute(sql, params).fetchall()]
        duration = int((time.perf_counter() - t0) * 1000)

        # 列名翻回本体属性名
        back = {v: k for k, v in cols.items()}
        out_rows = [{back.get(k, k): v for k, v in r.items()} for r in rows]
        return {"rows": out_rows, "row_count": len(out_rows),
                "columns": [back.get(c2, c2) for c2 in select],
                "raw_ref": f"mockc2:{table}", "duration_ms": duration}


# ---------------------------------------------------------------- Graph
# 关系名 → (起点实体, 终点实体, 起点属性, 终点属性)
GRAPH_RELATIONS: dict[str, tuple[str, str, str, str]] = {
    "triggers": ("CustomerOrder", "ProductionOrder", "orderId", "orderId"),
    "contains": ("ProductionOrder", "Operation", "woId", "woId"),
    "executed_at": ("Operation", "WorkCenter", "workCenterId", "workCenterId"),
}


class GraphAdapter:
    adapter_id = "graph"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        start = payload.get("start") or {}
        entity, ident = start.get("entity"), start.get("id")
        relations = payload.get("relations") or []
        if not entity or not ident:
            raise DeError("INVALID_REQUEST", "GRAPH_QUERY 需要 start.entity 与 start.id", stage="D2")
        if not relations:
            raise DeError("INVALID_REQUEST", "GRAPH_QUERY 需要 relations", stage="D2")
        depth = int(payload.get("depth", len(relations)) or len(relations))
        relations = relations[:depth]

        limit = int(ctx.get("limit", 100))
        if limit < 1:
            raise DeError("INVALID_REQUEST", "limit 必须为正整数", stage="D2")
        limit = min(limit, 500)
        chain: list[dict[str, Any]] = []
        cur_entity = entity
        cur_rows: list[dict[str, Any]] = []
        cur_ids = [ident]

        for rel in relations:
            if rel not in GRAPH_RELATIONS:
                raise DeError("INVALID_REQUEST", f"不支持的关系：{rel}", stage="D2",
                              detail={"known": sorted(GRAPH_RELATIONS)})
            frm, to, from_prop, to_prop = GRAPH_RELATIONS[rel]
            if frm != cur_entity:
                raise DeError("INVALID_REQUEST", f"关系 {rel} 起点应为 {frm}，当前是 {cur_entity}",
                              stage="D2")
            values = cur_ids if not cur_rows else [r.get(from_prop) for r in cur_rows]
            values = [v for v in values if v not in (None, "")]
            if not values:
                chain.append({"relation": rel, "entity": to, "rows": 0})
                cur_rows, cur_ids, cur_entity = [], [], to
                continue
            table = scenario.table_of(to)
            cols = scenario.columns_of(to)
            col = cols.get(to_prop, to_prop)
            holders = ",".join("?" * len(values))
            with scenario.transaction() as c:
                rows = [dict(r) for r in c.execute(
                    f"SELECT * FROM {table} WHERE {col} IN ({holders}) LIMIT ?",
                    (*values, limit)).fetchall()]
            back = {v: k for k, v in cols.items()}
            rows = [{back.get(k, k): v for k, v in r.items()} for r in rows]
            chain.append({"relation": rel, "entity": to, "rows": len(rows)})
            cur_entity, cur_rows = to, rows
            cur_ids = []

        return {"rows": cur_rows, "row_count": len(cur_rows),
                "columns": list(cur_rows[0].keys()) if cur_rows else [],
                "raw_ref": "mockgraph", "chain": chain, "duration_ms": 0}


# ---------------------------------------------------------------- Metric
class MetricAdapter:
    adapter_id = "metric"
    METRICS = {"metric.inventory.available", "metric.wc.daily_capacity",
               "metric.order.earliest_completion"} | set(capabilities_ext.EXT_METRICS)

    def compute(self, metric_ref: str, args: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        if metric_ref not in self.METRICS:
            raise DeError("CAPABILITY_UNAVAILABLE", f"指标未注册：{metric_ref}", stage="D1",
                          detail={"known": sorted(self.METRICS)})
        if metric_ref in capabilities_ext.EXT_METRICS:
            return capabilities_ext.compute_metric(metric_ref, args)
        if metric_ref == "metric.inventory.available":
            rows = configured_c2().execute({"entity_type": "Inventory", "filters": [
                {"property": "itemId", "operator": "eq", "value": args.get("item")},
                {"property": "plantId", "operator": "eq", "value": args.get("plant")},
            ]}, ctx)["rows"]
            if not rows:
                # 无命中：返回 EMPTY 语义（value/detail 都为空），绝不用 0 冒充"没有数据"
                return {"row_count": 0, "rows": [], "value": None, "detail": None,
                        "reason": "NO_ROW", "missing": {"item": args.get("item"),
                                                        "plant": args.get("plant")}}
            r = rows[0]
            avail = int(float(r.get("onHand") or 0)) + int(float(r.get("inTransit") or 0)) \
                - int(float(r.get("reserved") or 0))
            return {"value": avail, "detail": {"onHand": r.get("onHand"),
                                               "inTransit": r.get("inTransit"),
                                               "reserved": r.get("reserved")}, "rows": rows}
        if metric_ref == "metric.wc.daily_capacity":
            rows = configured_c2().execute({"entity_type": "WorkCenter", "filters": [
                {"property": "workCenterId", "operator": "eq", "value": args.get("workCenter")},
            ]}, ctx)["rows"]
            if not rows:
                return {"row_count": 0, "rows": [], "value": None, "detail": None,
                        "reason": "NO_ROW", "missing": {"workCenter": args.get("workCenter")}}
            r = rows[0]
            cap = float(r.get("standardCapacityPerDay") or 0) * float(r.get("efficiencyFactor") or 1)
            return {"value": round(cap, 2), "detail": {"formula": "std×eff"}, "rows": rows}
        # earliest_completion
        rows = configured_c2().execute({"entity_type": "ProductionOrder", "filters": [
            {"property": "orderId", "operator": "eq", "value": args.get("order")},
        ]}, ctx)["rows"]
        if not rows:
            return {"row_count": 0, "rows": [], "value": None, "detail": None,
                    "reason": "NO_ROW", "missing": {"order": args.get("order")}}
        ends = sorted(str(r.get("forecastEnd") or r.get("plannedEnd") or "") for r in rows)
        # 只保留日期部分：承诺日是日期粒度，datetime 直接比字符串会把"当天完成"判成延误
        latest = ends[-1][:10] if ends and ends[-1] else None
        return {"value": latest, "detail": {"woCount": len(rows), "raw": ends[-1] if ends else None},
                "rows": rows}


# ---------------------------------------------------------------- Rule
class RuleAdapter:
    adapter_id = "rule"
    RULES = {"rule.atp.can_commit", "rule.moq.min_batch", "rule.capacity.overload"} \
        | REPLENISHMENT_RULE_REFS | set(capabilities_ext.EXT_RULES)

    def evaluate(self, rule_ref: str, inputs: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        if rule_ref == NETTED_RULE_REF:
            from .netted_replenishment_service import evaluate_netted_rule

            return evaluate_netted_rule(inputs, ctx)
        if rule_ref not in self.RULES:
            raise DeError("CAPABILITY_UNAVAILABLE", f"规则未注册：{rule_ref}", stage="D1",
                          detail={"known": sorted(self.RULES)})
        if rule_ref == LEGACY_RULE_REF:
            from . import fg_support

            return fg_support.evaluate_so1002_rule(inputs, ctx)
        if rule_ref == GOVERNED_RULE_REF:
            from .replenishment_service import evaluate_governed_rule

            return evaluate_governed_rule(inputs, ctx)
        if rule_ref in capabilities_ext.EXT_RULES:
            return capabilities_ext.evaluate_rule(rule_ref, inputs)
        if rule_ref == "rule.atp.can_commit":
            qty = float(inputs.get("qty") or 0)
            available = float(inputs.get("available") or 0)
            # 统一截到日期粒度再比，避免 datetime 与 date 混比
            earliest = str(inputs.get("earliest") or "")[:10]
            requested = str(inputs.get("requested_date") or "")[:10]
            gap = max(0, int(qty - available))
            date_ok = bool(earliest) and bool(requested) and earliest <= requested
            ok = gap == 0 and date_ok
            reasons = []
            if gap > 0:
                reasons.append(f"缺口 {gap} 件")
            if not date_ok:
                reasons.append(f"最早可完成 {earliest} 晚于要求 {requested}")
            return {"value": ok, "detail": {"gap": gap, "date_ok": date_ok,
                                            "reason_chain": reasons or ["库存与时效均满足"]}}
        if rule_ref == "rule.moq.min_batch":
            qty = float(inputs.get("qty") or 0)
            moq = float(inputs.get("min_batch") or 0)
            ok = qty >= moq
            return {"value": ok, "detail": {"qty": qty, "min_batch": moq,
                                            "reason_chain": [] if ok else [f"低于最小批量 {moq}"]}}
        load = float(inputs.get("load") or 0)
        capacity = float(inputs.get("capacity") or 0)
        ok = load > capacity
        return {"value": ok, "detail": {"load": load, "capacity": capacity}}


# ---------------------------------------------------------------- Doc
class DocAdapter:
    """文档检索：本地语料的关键词打分（BM25 的简化版）。

    真实环境换成 RAG 组件；接口形态不变（query + filters → rows + score）。
    """

    adapter_id = "doc"

    def execute(self, payload: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
        query = str(payload.get("query") or "").strip()
        if not query:
            raise DeError("INVALID_REQUEST", "DOCUMENT_RETRIEVAL 需要 query", stage="D2")
        filters = payload.get("filters") or []
        top_k = int(payload.get("top_k") or ctx.get("limit") or 5)
        if top_k < 1:
            raise DeError("INVALID_REQUEST", "top_k 必须为正整数", stage="D2")
        top_k = min(top_k, 20)

        where, params = self._where(filters)
        try:
            with scenario.transaction() as c:
                rows = [dict(r) for r in c.execute(
                    f"SELECT * FROM document{where} LIMIT 500", params).fetchall()]
        except sqlite3.OperationalError as exc:
            if "no such table: document" not in str(exc).lower():
                raise
            return {
                "rows": [],
                "row_count": 0,
                "columns": [],
                "raw_ref": "doc:no-corpus",
                "reason": "NO_CORPUS",
                "duration_ms": 0,
            }
        if not rows:
            return {"rows": [], "row_count": 0, "columns": [], "raw_ref": "doc:empty",
                    "duration_ms": 0}

        terms = [t for t in _tokenize(query) if t]
        cols = scenario.columns_of("Document")
        back = {v: k for k, v in cols.items()}
        scored = []
        for r in rows:
            text = f"{r.get('title','')} {r.get('content','')}"
            score = sum(text.count(t) for t in terms)
            if any(t in r.get("title", "") for t in terms):
                score += 2  # 标题命中加权
            if score > 0:
                scored.append((score, r))
        scored.sort(key=lambda x: (-x[0], x[1].get("doc_id", "")))
        top = []
        for s, r in scored[:top_k]:
            row = {back.get(k, k): v for k, v in r.items() if k != "content"}
            row["score"] = s
            top.append(row)
        return {"rows": top, "row_count": len(top),
                "columns": ["docId", "itemId", "docType", "title", "score"],
                "raw_ref": f"doc:terms={len(terms)}", "duration_ms": 0}

    def _where(self, filters: list[dict[str, Any]]) -> tuple[str, list[Any]]:
        cols = scenario.columns_of("Document")
        clauses, params = [], []
        for f in filters:
            col = cols.get(f.get("property"))
            if not col:
                raise DeError("INVALID_REQUEST", f"文档属性未映射：{f.get('property')}", stage="D2")
            if f.get("operator") in ("eq", "in"):
                if f["operator"] == "in":
                    vals = f.get("value") or []
                    clauses.append(f"{col} IN ({','.join('?' * len(vals))})")
                    params.extend(vals)
                else:
                    clauses.append(f"{col} = ?")
                    params.append(f.get("value"))
            else:
                raise DeError("INVALID_REQUEST", "文档检索只支持 eq / in", stage="D2")
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def _tokenize(text: str) -> list[str]:
    """中文按 2-gram + 英文数字按词切。"""
    import re
    tokens: list[str] = []
    for seg in re.findall(r"[\u4e00-\u9fa5]+|[A-Za-z0-9_]+", text):
        if re.match(r"[A-Za-z0-9_]", seg):
            tokens.append(seg.lower())
        else:
            tokens.extend(seg[i:i + 2] for i in range(max(1, len(seg) - 1)))
    return tokens


# ---------------------------------------------------------------- Auth（模拟 G1）
class MockAuthAdapter:
    adapter_id = "g1"

    def _policy(self) -> dict[str, Any]:
        p = DATA_DIR / "roles.json"
        if p.exists():
            return read_json(p)
        return {}

    def decide(self, principal: dict[str, Any], resource: dict[str, Any],
               action: str, context: dict[str, Any]) -> dict[str, Any]:
        policy = self._policy()
        user_id = (principal or {}).get("user_id")
        roles = (principal or {}).get("roles") or []
        if not user_id:
            return {"decision": "DENY", "reason": "principal 缺少 user_id"}
        if not policy:
            return {"decision": "DENY", "reason": "授权策略未加载（默认拒绝）"}

        users = policy.get("users", {})
        if user_id in users:
            allowed_roles = users[user_id].get("roles", [])
            obligations = users[user_id].get("obligations", [])
        else:
            allowed_roles = policy.get("default_roles", [])
            obligations = []
        if not set(roles) & set(allowed_roles):
            return {"decision": "DENY", "reason": f"角色 {roles} 不在允许集合 {allowed_roles}"}
        return {"decision": "ALLOW", "reason": "角色授权通过",
                "obligations": obligations, "policy_id": policy.get("policy_id", "mock")}


class FileAuditAdapter:
    adapter_id = "g2"

    def emit(self, event: dict[str, Any]) -> None:
        path = DATA_DIR / "audit.jsonl"
        line = dumps_json(event) + "\n"
        with _audit_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
