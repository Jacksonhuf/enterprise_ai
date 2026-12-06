"""P2 剩余：决策链摘要、按计划过滤、两次决策对比。"""
from __future__ import annotations

from app import api, decisions, e, store


def _reset() -> None:
    store.init()
    with store.transaction() as conn:
        conn.execute("DELETE FROM de_decision")


def _invoke(qty: int, key: str = "step_chain_test") -> None:
    store.init()
    e.invoke("svc.scenario.qty-increase", "1.0.0",
             {"order_id": "SO1002", "new_qty": qty},
             principal={"user_id": "u_manager", "roles": ["manager"]},
             correlation={"request_id": f"req_chain_{qty}", "plan_step_key": key})


def test_chain_verifies_and_filters():
    _reset()
    _invoke(350)
    _invoke(300)
    out = decisions.verify_chain(100)
    assert out["ok"] is True and out["count"] >= 2
    rows = decisions.list_decisions(10, plan_step_key="step_chain_test")
    assert len(rows) >= 2
    assert all(row["chain_digest"].startswith("sha256:") for row in rows)


def test_compare_reports_difference():
    _reset()
    _invoke(350)
    synthetic = decisions.record(
        "svc.test", "1.0.0",
        {"commitment": {"date": "2026-05-01", "type": "标准", "confidence": 50, "risk": "高"},
         "gaps_basis": {}},
        [], [], principal={"user_id": "u"}, plan_step_key="step_chain_test",
    )
    rows = decisions.list_decisions(10, plan_step_key="step_chain_test")
    real = next(row for row in rows if row["service"]["service_id"] != "svc.test")
    out = api.compare_decisions(real["decision_id"], other=synthetic["decision_id"])
    assert out["matches"] is False
    assert any(d["field"] == "outcome" for d in out["differences"])
