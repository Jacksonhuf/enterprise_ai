"""按 plan_step_key 列任务（恢复/续跑用）。"""
from __future__ import annotations

import uuid

from app import api, d


def _run(key: str) -> dict:
    env = {
        "task_id": f"tsk_step_{uuid.uuid4().hex[:10]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.finished_item"},
        "payload": {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 120, "min_batch": 100}},
        "correlation_context": {"request_id": "req_task_step", "plan_step_key": key},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"
    return result


def test_list_tasks_by_plan_step():
    key = f"step_{uuid.uuid4().hex[:8]}"
    first = _run(key)
    second = _run(key)

    out = api.tasks_by_plan_step(plan_step_key=key, limit=10)
    assert out["count"] == 2
    ids = {item["task_id"] for item in out["items"]}
    assert ids == {first["task_id"], second["task_id"]}
    for item in out["items"]:
        assert item["status"] == "SUCCESS"
        assert item["capability"] == "BASIC_RULE"
        assert item["asset_id"] == "asset:supplychain.finished_item"


def test_list_tasks_requires_key():
    import pytest

    from app.errors import DeError

    with pytest.raises(DeError):
        api.tasks_by_plan_step(plan_step_key="", limit=10)
