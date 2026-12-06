"""P2：执行成功后记录决策 + 历史回放。"""
from __future__ import annotations

from app import api, decisions, e, store


def _invoke():
    store.init()
    return e.invoke(
        "svc.scenario.qty-increase", "1.0.0",
        {"order_id": "SO1002", "new_qty": 350},
        principal={"user_id": "u_manager", "roles": ["manager"]},
    )


def test_scenario_records_decision_with_graph():
    out = _invoke()
    assert out["status"] == "SUCCESS" and out["data"].get("commitment")
    rows = decisions.list_decisions(10)
    assert rows, "场景成功后应落一条决策"
    top = decisions.get_decision(rows[0]["decision_id"])
    assert top is not None
    assert top["graph"]["stats"]["nodes"] >= 5
    assert top["graph"]["stats"]["decisions"] == 1
    assert top["evidence_refs"]


def test_decision_api_list_and_get():
    _invoke()
    listing = api.list_decisions(limit=5)
    assert listing["count"] >= 1
    first = listing["items"][0]
    detail = api.get_decision(first["decision_id"])
    assert detail["decision_id"] == first["decision_id"]
    assert detail["graph"]["nodes"]
