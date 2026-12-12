"""B2 真实缺口处理器：SO1002 demand=200, available=20 → gap=180。"""
from __future__ import annotations

import pytest

from app import capabilities_ext, d1, d2, scenario
from app.errors import DeError
from app.fg_context import authorization
from app.fg_support import REAL_SHORTAGE_METRIC_ASSET_ID, asset_context_items


class _Auth:
    headers = {}

    def decide(self, *args):
        return {"decision": "ALLOW", "obligations": []}


def test_shortage_qty_real_so1002_gap_180():
    scenario.ensure()
    out = capabilities_ext.compute_metric(
        "metric.shortage-qty.real",
        {"order_id": "SO1002"},
    )
    assert out["value"] == 180.0
    assert out["gap"] == 180.0
    assert out["demand"] == 200.0
    assert out["available"] == 20.0
    assert out["detail"]["formula"].startswith("max(0,")


def test_shortage_qty_real_accepts_parameters_wrapper():
    scenario.ensure()
    out = capabilities_ext.compute_metric(
        "metric.shortage-qty.real",
        {"parameters": {"order_id": "SO1002", "target_quantity": 350}},
    )
    assert out["value"] == 330.0
    assert out["demand"] == 350.0
    assert out["order_quantity"] == 200.0
    assert out["available"] == 20.0
    assert out["demand_source"] == "TARGET_QUANTITY"
    assert out["detail"]["target_quantity"] == 350
    assert out["detail"]["formula"] == "max(0, target_quantity - inventory.available_qty)"
    assert "目标需求 350" in out["summary"]


def test_shortage_qty_real_fallback_marks_order_quantity_source():
    scenario.ensure()
    out = capabilities_ext.compute_metric(
        "metric.shortage-qty.real",
        {"order_id": "SO1002"},
    )
    assert out["value"] == 180.0
    assert out["demand_source"] == "CUSTOMER_ORDER_QUANTITY"
    assert out["detail"]["target_quantity"] is None


@pytest.mark.parametrize("value", [0, -1, 100001, 350.5, "350", True])
def test_shortage_qty_real_rejects_invalid_target_quantity(value):
    scenario.ensure()
    with pytest.raises(DeError) as raised:
        capabilities_ext.compute_metric(
            "metric.shortage-qty.real",
            {"order_id": "SO1002", "target_quantity": value},
        )
    assert raised.value.code == "INVALID_REQUEST"


def test_b2_handler_binding():
    assert capabilities_ext.B2_METRIC_HANDLERS["metric-shortage-qty"] == (
        "metric.shortage-qty.real"
    )


def test_local_catalog_context_ready():
    item = asset_context_items(REAL_SHORTAGE_METRIC_ASSET_ID, "EXECUTION_CONTEXT")
    assert item["execution_readiness"] == "READY"
    assert item["asset"]["kind"] == "B2_METRIC"
    assert item["asset"]["professional_ref"]["object_id"] == "metric-shortage-qty"


def test_b2_metric_reaches_d2_via_local_asset(monkeypatch):
    scenario.ensure()
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    monkeypatch.delenv("DE_A4_MODE", raising=False)
    token = authorization.set(_Auth())
    try:
        env = {
            "task_id": "tsk_b2_shortage_real",
            "capability_type": "BASIC_METRIC",
            "target": {"asset_id": REAL_SHORTAGE_METRIC_ASSET_ID},
            "payload": {"parameters": {"order_id": "SO1002"}},
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        ctx: dict = {}
        d1._c_asset(env, ctx)
        assert ctx["asset"]["handler_ref"] == "metric.shortage-qty.real"
        out = d2.dispatch({
            "envelope": env,
            "asset": ctx["asset"],
            "limit": 100,
            "timeout_ms": 5000,
            "obligations": [],
        })
        assert out["status"] == "SUCCESS"
        assert out["data"]["value"] == 180.0
        assert out["data"]["gap"] == 180.0
    finally:
        authorization.reset(token)


def test_b2_metric_target_quantity_reaches_d2(monkeypatch):
    scenario.ensure()
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    monkeypatch.delenv("DE_A4_MODE", raising=False)
    token = authorization.set(_Auth())
    try:
        env = {
            "task_id": "tsk_b2_shortage_target",
            "capability_type": "BASIC_METRIC",
            "target": {"asset_id": REAL_SHORTAGE_METRIC_ASSET_ID},
            "payload": {
                "parameters": {"order_id": "SO1002", "target_quantity": 350}
            },
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        ctx: dict = {}
        d1._c_asset(env, ctx)
        out = d2.dispatch({
            "envelope": env,
            "asset": ctx["asset"],
            "limit": 100,
            "timeout_ms": 5000,
            "obligations": [],
        })
        assert out["status"] == "SUCCESS"
        assert out["data"]["value"] == 330.0
        assert out["data"]["detail"]["target_quantity"] == 350
        assert out["data"]["detail"]["demand_source"] == "TARGET_QUANTITY"
    finally:
        authorization.reset(token)
