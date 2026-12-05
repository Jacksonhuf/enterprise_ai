"""业务图谱导出（关系图）测试。"""
from __future__ import annotations

import uuid

from app import api, d, graph_export

COMPOSED = {
    "gaps_basis": {"base_qty": 350, "fg_available": 20, "produce_qty": 330,
                   "total_gap": 469.9, "earliest_arrival": "2026-04-07"},
    "gaps": [
        {"item": "COMP_CHIP_X1", "required": 336.6, "available": 60, "gap": 276.6},
        {"item": "COMP_BOARD_A", "required": 333.3, "available": 320, "gap": 13.3},
    ],
    "load": [{"work_center": "WC_SMT_01", "hours": 13.55, "daily_capacity": 14.4}],
    "commitment": {"date": "2026-04-07", "type": "标准", "confidence": 67, "risk": "中"},
}


def _rule_evidence() -> str:
    env = {
        "task_id": f"tsk_graph_{uuid.uuid4().hex[:10]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.finished_item"},
        "payload": {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 120, "min_batch": 100}},
        "correlation_context": {"request_id": "req_graph"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"
    return result["evidence_ref"]


def test_export_rule_evidence_has_asset_and_rule():
    graph = graph_export.export([_rule_evidence()])
    types = {n["type"] for n in graph["nodes"]}
    assert "业务对象" in types and "业务规则" in types
    assert graph["stats"]["nodes"] >= 2


def test_export_composed_result_has_business_layers():
    ref = _rule_evidence()
    graph = graph_export.export([ref], data=COMPOSED, title="SO1002 加到 350")
    by_type = {}
    for n in graph["nodes"]:
        by_type.setdefault(n["type"], []).append(n)
    assert by_type["订单与需求"] and by_type["成品"]
    assert len(by_type["物料"]) == 2
    assert by_type["工作中心"]
    assert len(by_type["decision"]) == 1
    decision = by_type["decision"][0]
    assert "2026-04-07" in decision["content"]
    edges = {(e["source_id"], e["type"]) for e in graph["edges"]}
    assert any(t == "缺口影响" for _, t in edges)
    assert any(t == "负荷影响" for _, t in edges)


def test_graph_api_accepts_composed_payload():
    out = api.graph_export({"evidence_ids": [], "data": COMPOSED, "title": "t"})
    assert out["stats"]["decisions"] == 1
    assert out["graph_id"].startswith("deg_")

def test_graph_api_supports_plan_step_key():
    key = f"step_{uuid.uuid4().hex[:8]}"
    for i in range(2):
        env = {
            "task_id": f"tsk_plan_{uuid.uuid4().hex[:8]}",
            "capability_type": "BASIC_RULE",
            "target": {"asset_id": "asset:supplychain.finished_item"},
            "payload": {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 120 + i, "min_batch": 100}},
            "correlation_context": {"request_id": "req_plan", "plan_step_key": key},
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        result, status = d.handle(env)
        assert status == 200 and result["status"] == "SUCCESS"

    out = api.graph_export({"plan_step_key": key})
    assert out["stats"]["evidence"] == 2
    assert len(out["nodes"]) >= 1

def test_decision_has_outgoing_evidence_edges():
    """Semantica Explorer 的因果链按出边遍历，决策必须能指向依据。"""
    graph = graph_export.export([], data=COMPOSED, title="t")
    decision_ids = [n["id"] for n in graph["nodes"] if n["type"] == "decision"]
    assert decision_ids
    did = decision_ids[0]
    out_edges = [e for e in graph["edges"] if e["source_id"] == did]
    assert out_edges, "决策节点缺少出边，Explorer 因果链会为空"
    assert any(e["type"].startswith("依据") for e in out_edges)
