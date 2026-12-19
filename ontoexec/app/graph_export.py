"""把 D/E 证据导出成业务图谱（节点=业务对象，边=业务关系）。

供 console 的分层关系图使用，也可导出 JSON 交给 Semantica Explorer 打开。
不改变执行链路，只读。
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Iterable

from . import store
from .fg_json_store import loads_json

ITEM_CN = {
    "COMP_CHIP_X1": "芯片", "COMP_BOARD_A": "主板", "COMP_CASE_A": "外壳",
    "COMP_TESTKIT": "测试工装", "COMP_PANEL_C": "面板", "COMP_CHIP_X1_ALT": "替代芯片",
}
ASSET_CN = {
    "supplychain.customer_order": "客户订单", "supplychain.finished_item": "成品 A100",
    "supplychain.work_order": "生产工单", "supplychain.material": "物料主数据",
    "supplychain.supplier": "供应商", "supplychain.work_center": "工作中心",
}
RULE_CN = {
    "rule.fg.so1002_replenishment": "当订单需求增加后，先扣除成品可用量，再按 BOM 计算物料需求；出现缺口时提示人工复核。",
    "rule.demo.so1002-review": "当物料缺口大于 0 时，需要人工复核承诺日；缺口为 0 时不需要复核。",
}
WC_CN = {
    "WC_SMT_01": "SMT-01 贴片", "WC_ASM_01": "组装线-01", "WC_TEST_01": "测试线-01",
    "WC_PACK_01": "包装线-01", "WC_MANUAL_01": "手工替代线",
}


def _task_result(evidence: dict[str, Any]) -> dict[str, Any]:
    # The legacy evidence exporter is not a delegated graph read and must not
    # reuse live facts saved by the governed C1 execution path.
    if (evidence.get("upstream") or {}).get("source") == "GOVERNED_C1_GRAPH":
        return {}
    task = store.get_task(evidence.get("task_id") or "") or {}
    result = task.get("result")
    if isinstance(result, str):
        try:
            result = loads_json(result)
        except ValueError:
            result = None
    if not isinstance(result, dict) or "c1_graph" in (result.get("data") or {}):
        return {}
    return result


def _node(nodes: dict[str, dict], node_id: str, node_type: str, content: str, **props: Any) -> None:
    if node_id in nodes:
        return
    nodes[node_id] = {
        "id": node_id, "type": node_type, "content": content,
        "properties": {k: v for k, v in props.items() if v is not None},
    }


def _edge(edges: list[dict], seen: set[tuple], source: str, target: str, rel: str, weight: float = 1.0) -> None:
    key = (source, target, rel)
    if key in seen:
        return
    seen.add(key)
    edges.append({"source_id": source, "target_id": target, "type": rel, "weight": weight})


def export(evidence_ids: Iterable[str], data: dict[str, Any] | None = None,
           title: str | None = None) -> dict[str, Any]:
    """按证据集合构建业务图谱。"""
    ids = [str(x) for x in evidence_ids if x][:20]
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    seen: set[tuple] = set()
    refs: list[dict] = []
    decisions = 0

    for eid in ids:
        ev = store.get_evidence(eid)
        if not ev:
            continue
        snap = ev.get("data_snapshot") or {}
        refs.append({"evidence_id": eid, "task_id": ev.get("task_id"),
                     "asset": (ev.get("asset") or {}).get("id"),
                     "version": (ev.get("asset") or {}).get("version"),
                     "as_of": snap.get("as_of"),
                     "capability": (ev.get("capability") or {}).get("type")})
        result = _task_result(ev)
        rdata = result.get("data") or {}
        asset = ev.get("asset") or {}
        asset_id = str(asset.get("id") or "unknown")
        asset_name = ASSET_CN.get(asset_id.replace("asset:", ""), asset_id.split(".")[-1] if asset_id else "业务对象")
        _node(nodes, f"asset:{asset_id}", "业务对象",
              f"{asset_name} · 版本 {asset.get('version') or '—'}", kind=asset.get("kind"))

        decision_id = f"decision:{ev.get('task_id') or eid}"
        for rule in ev.get("rules_applied") or []:
            rid = str((rule or {}).get("id") or "rule")
            _node(nodes, f"rule:{rid}", "业务规则", f"规则 {rid.split('.')[-1]}",
                  **{"规则内容": RULE_CN.get(rid)})
            _edge(edges, seen, f"rule:{rid}", f"asset:{asset_id}", "判定依据")

        rows = rdata.get("rows")
        # A rule's output is a calculation, not evidence of a data query.
        if isinstance(rows, list) and (ev.get("capability") or {}).get("type") in (
                "RELATIONAL_SEMANTIC_QUERY", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL"):
            first = rows[0] if rows else {}
            summary = "，".join(f"{key} = {value}" for key, value in first.items()) if isinstance(first, dict) else ""
            _node(nodes, f"result:{eid}", "查询结果",
                  f"返回 {len(rows)} 行" + (f"：{summary}" if summary else ""))
            _edge(edges, seen, f"asset:{asset_id}", f"result:{eid}", "查询结果")

        gb = rdata.get("gaps_basis") or {}
        if gb.get("base_qty") is not None:
            _node(nodes, "demand", "订单与需求", f"目标 {gb['base_qty']} 台")
            _edge(edges, seen, "demand", f"asset:{asset_id}", "需求")

        for gap in (rdata.get("gaps") or []):
            item = str(gap.get("item") or "")
            if not item:
                continue
            label = ITEM_CN.get(item, item)
            _node(nodes, f"mat:{item}", "物料",
                  f"{label} · 需求 {gap.get('required')} · 可用 {gap.get('available')} · 缺口 {gap.get('gap')}")
            _edge(edges, seen, f"asset:{asset_id}", f"mat:{item}", "BOM 用量")
            if (rdata.get("commitment") or {}).get("date"):
                _edge(edges, seen, f"mat:{item}", decision_id, "缺口影响")

        for wc in (rdata.get("load") or []):
            wid = str(wc.get("work_center") or "")
            if not wid:
                continue
            _node(nodes, f"wc:{wid}", "工作中心",
                  f"{WC_CN.get(wid, wid)} · 负荷 {wc.get('hours')}h / 日产能 {wc.get('daily_capacity')}h")
            _edge(edges, seen, f"wc:{wid}", decision_id, "负荷影响")

        commitment = rdata.get("commitment") or {}
        if commitment.get("date"):
            decisions += 1
            conf = commitment.get("confidence")
            _node(
                nodes, decision_id, "decision",
                f"承诺 {commitment.get('date')} · {commitment.get('type')} · 把握 {conf}% · 风险 {commitment.get('risk')}",
                category="交付承诺",
                scenario=str((result.get("service") or {}).get("service_id") or "交付承诺"),
                reasoning=f"缺口合计 {(gb.get('total_gap') if gb else None)}；最早到料 {gb.get('earliest_arrival') if gb else None}；规则 ATP；方案 {commitment.get('type')}",
                outcome=f"{commitment.get('date')} {commitment.get('type')}，把握 {conf}%",
                confidence=(float(conf) / 100.0) if conf is not None else 0.0,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
            _edge(edges, seen, "demand", decision_id, "承诺对象")
            for rule in ev.get("rules_applied") or []:
                rid = str((rule or {}).get("id") or "rule")
                _edge(edges, seen, f"rule:{rid}", decision_id, "判定依据")

    # 组合结果（E 场景服务）补充：需求/缺口/产能/决策
    composed = data or {}
    gb2 = composed.get("gaps_basis") or {}
    decision_id = "decision:answer"
    if gb2.get("base_qty") is not None:
        _node(nodes, "demand", "订单与需求", f"目标 {gb2['base_qty']} 台")
    if gb2.get("fg_available") is not None:
        _node(nodes, "fg", "成品", f"现货可用 {gb2['fg_available']} 台 · 需投产 {gb2.get('produce_qty')} 台")
        _edge(edges, seen, "demand", "fg", "需求")
    for gap in (composed.get("gaps") or []):
        item = str(gap.get("item") or "")
        if not item:
            continue
        label = ITEM_CN.get(item, item)
        _node(nodes, f"mat:{item}", "物料",
              f"{label} · 需求 {gap.get('required')} · 可用 {gap.get('available')} · 缺口 {gap.get('gap')}")
        _edge(edges, seen, "fg", f"mat:{item}", "BOM 用量")
        _edge(edges, seen, f"mat:{item}", decision_id, "缺口影响")
    for wc in (composed.get("load") or []):
        wid = str(wc.get("work_center") or "")
        if not wid:
            continue
        _node(nodes, f"wc:{wid}", "工作中心",
              f"{WC_CN.get(wid, wid)} · 负荷 {wc.get('hours')}h / 日产能 {wc.get('daily_capacity')}h")
        _edge(edges, seen, f"wc:{wid}", decision_id, "负荷影响")
    commitment = composed.get("commitment") or {}
    if commitment.get("date"):
        conf = commitment.get("confidence")
        _node(
            nodes, decision_id, "decision",
            f"承诺 {commitment.get('date')} · {commitment.get('type')} · 把握 {conf}% · 风险 {commitment.get('risk')}",
            category="交付承诺",
            scenario=title or "交付承诺",
            reasoning=f"缺口合计 {gb2.get('total_gap')}；最早到料 {gb2.get('earliest_arrival')}；按 ATP 规则判定",
            outcome=f"{commitment.get('date')} {commitment.get('type')}，把握 {conf}%",
            confidence=(float(conf) / 100.0) if conf is not None else 0.0,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        _edge(edges, seen, "demand", decision_id, "承诺对象")
        _node(nodes, "rule:atp", "业务规则", "ATP 承诺规则：可用量 + 最早完工 ≤ 客户需求日")
        _edge(edges, seen, "rule:atp", decision_id, "判定依据")
        # Explorer 的因果链按“出边”遍历，补一组决策 → 依据 的关系
        for gap in (composed.get("gaps") or []):
            item = str(gap.get("item") or "")
            if item:
                _edge(edges, seen, decision_id, f"mat:{item}", "依据 · 缺口")
        for wc in (composed.get("load") or []):
            wid = str(wc.get("work_center") or "")
            if wid:
                _edge(edges, seen, decision_id, f"wc:{wid}", "依据 · 负荷")
        _edge(edges, seen, decision_id, "rule:atp", "依据 · 规则")
        _edge(edges, seen, decision_id, "demand", "针对订单")

    # OTD 校验型结果（can_commit/gap/earliest，无 commitment）
    if composed.get("can_commit") is not None and not (composed.get("commitment") or {}).get("date"):
        _node(nodes, "demand", "订单与需求", "按原交期判断")
        if composed.get("gap") is not None:
            _node(nodes, "gap", "物料", f"缺口 {composed.get('gap')} 件")
            _edge(edges, seen, "gap", "decision:answer", "缺口影响")
        _node(nodes, "decision:answer", "decision",
              f"结论：{'不能按原交期' if composed.get('can_commit') is False else '可以按原交期'}"
              f"{(' · 最早 ' + str(composed.get('earliest'))) if composed.get('earliest') else ''}",
              category="交付承诺", scenario=title or "交付校验",
              reasoning=str(composed.get("reason_chain") or "按 ATP 规则判断"),
              outcome=("不能按原交期" if composed.get("can_commit") is False else "可以按原交期"),
              confidence=0.0, timestamp=datetime.now(timezone.utc).isoformat())
        _node(nodes, "rule:atp", "业务规则", "ATP 承诺规则：可用量 + 最早完工 ≤ 客户需求日")
        _edge(edges, seen, "rule:atp", "decision:answer", "判定依据")

    graph = {
        "graph_id": "deg_" + sha256("|".join(ids).encode("utf-8")).hexdigest()[:12],
        "nodes": list(nodes.values()),
        "edges": [e for e in edges if e["source_id"] != e["target_id"]],
        "refs": refs,
        "stats": {"nodes": len(nodes), "edges": len(edges), "evidence": len(refs),
                  "decisions": sum(1 for n in nodes.values() if n["type"] == "decision")},
    }
    return graph
