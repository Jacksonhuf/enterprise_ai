"""按 plan_step_key 查证据（联调对账用）。"""
from __future__ import annotations

import uuid

from app import api, d, store


def _run(key: str, idx: int) -> dict:
    env = {
        "task_id": f"tsk_ev_step_{uuid.uuid4().hex[:10]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.finished_item"},
        "payload": {"rule_ref": "rule.moq.min_batch",
                    "inputs": {"qty": 120 + idx, "min_batch": 100}},
        "correlation_context": {"request_id": "req_step", "plan_step_key": key},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"
    return result


def test_list_evidence_by_plan_step_key():
    key = f"step_{uuid.uuid4().hex[:8]}"
    first = _run(key, 0)
    second = _run(key, 1)

    out = api.evidence_by_plan_step(plan_step_key=key, limit=10)
    assert out["count"] == 2
    ids = {item["evidence_id"] for item in out["items"]}
    assert ids == {first["evidence_ref"], second["evidence_ref"]}
    for item in out["items"]:
        assert item["capability"] == "BASIC_RULE"
        assert item["provider"] == "rule"
        assert item["result_digest"].startswith("sha256:")


def test_list_evidence_requires_key():
    import pytest

    from app.errors import DeError

    with pytest.raises(DeError) as exc:
        api.evidence_by_plan_step(plan_step_key="", limit=10)
    assert exc.value.code == "INVALID_REQUEST"
