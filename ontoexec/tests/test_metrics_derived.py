"""派生指标测试：预计准时交付率（预测口径）。"""
from __future__ import annotations

from app import d

ENV = {
    "task_id": "tsk_metric_otd_0001",
    "capability_type": "BASIC_METRIC",
    "target": {"asset_id": "asset:supplychain.finished_item"},
    "payload": {"metric_ref": "metric.order.projected_otd_rate", "inputs": {}},
    "correlation_context": {"request_id": "req_otd", "plan_step_key": "otd"},
    "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
}


def test_projected_otd_rate_is_computable():
    result, status = d.handle(ENV)
    assert status == 200 and result["status"] == "SUCCESS"
    data = result["data"]
    assert data["value"] == 1.0
    assert data["detail"]["total"] == 4
    assert data["detail"]["on_time"] == 4
    assert data["detail"]["scope"] == "预计口径"


def test_projected_otd_records_plan_step_key():
    from app import store

    result, status = d.handle({**ENV, "task_id": "tsk_metric_otd_0002"})
    ev = store.get_evidence(result["evidence_ref"])
    assert ev["plan_step_key"] == "otd"
    assert ev["capability"]["type"] == "BASIC_METRIC"
