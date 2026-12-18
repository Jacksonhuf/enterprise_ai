"""B2 指标/规则接入 D1/D2 的定向测试（SO1002 样板）。"""
from __future__ import annotations

from app import asset_resolver, capabilities_ext, d1, d2, scenario
from app.fg_context import authorization


class _Auth:
    headers = {}

    def decide(self, *args):
        return {"decision": "ALLOW", "obligations": []}


class _B2Resolver:
    object_id = "demo-so1002-metric"

    def context(self, auth, asset_id, level):
        return {
            "asset": {
                "kind": "B2_METRIC",
                "status": "EFFECTIVE",
                "professional_ref": {"object_id": self.object_id},
                "lifecycle_revision": 1,
            },
            "professional_content": {
                "title": "物料缺口数量",
                "definition_digest": "a" * 64,
            },
            "execution_readiness": "NOT_READY",
        }, "1"


def test_so1002_b2_metric_and_rule_handlers():
    scenario.ensure()
    metric = capabilities_ext.compute_metric(
        "metric.demo.so1002-chip-gap",
        {"order_id": "SO1002", "target_quantity": 350, "item_id": "COMP_CHIP_X1"},
    )
    assert metric["value"] == 276.6
    assert metric["detail"]["produce_qty"] == 330.0
    rule = capabilities_ext.EXT_RULES["rule.demo.so1002-review"]["fn"]({"gap": 276.6})
    assert rule["value"] is True


def test_b2_metric_reaches_d2(monkeypatch):
    scenario.ensure()
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    monkeypatch.setattr(asset_resolver, "configured", lambda: _B2Resolver())
    token = authorization.set(_Auth())
    try:
        ctx: dict = {}
        env = {
            "task_id": "tsk_b2_metric",
            "capability_type": "BASIC_METRIC",
            "target": {"asset_id": "a" * 32},
            "payload": {"order_id": "SO1002", "target_quantity": 350,
                        "item_id": "COMP_CHIP_X1"},
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        d1._c_asset(env, ctx)
        assert ctx["asset"]["kind"] == "B2_METRIC"
        assert ctx["asset"]["handler_ref"] == "metric.demo.so1002-chip-gap"
        out = d2.dispatch({"envelope": env, "asset": ctx["asset"], "limit": 100,
                           "timeout_ms": 5000, "obligations": []})
        assert out["status"] == "SUCCESS"
        assert out["data"]["value"] == 276.6
    finally:
        authorization.reset(token)


def test_b2_rule_reaches_d2(monkeypatch):
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    token = authorization.set(_Auth())
    try:
        asset = {
            "id": "b" * 32, "version": "1", "kind": "B2_RULE", "status": "EFFECTIVE",
            "handler_ref": "rule.demo.so1002-review",
            "b2_object_id": "demo-so1002-rule", "digest": "b" * 64,
        }
        env = {
            "task_id": "tsk_b2_rule",
            "capability_type": "BASIC_RULE",
            "target": {"asset_id": "b" * 32},
            "payload": {"inputs": {"gap": 276.6}},
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        out = d2.dispatch({"envelope": env, "asset": asset, "limit": 100,
                           "timeout_ms": 5000, "obligations": []})
        assert out["status"] == "SUCCESS"
        assert out["data"]["value"] is True
    finally:
        authorization.reset(token)


def test_real_b2_shortage_qty_uses_c1_rows(monkeypatch):
    def rows(sql, params):
        if "customer_orders" in sql:
            return [{"order_id": params[0], "item_id": "FG_A100", "quantity": 200}]
        return [{"available_qty": 20}]

    monkeypatch.setattr(capabilities_ext, "_c1_rows", rows)
    out = capabilities_ext.compute_metric("metric.shortage-qty.real", {"order_id": "SO1002"})
    assert out["value"] == 180.0
    assert out["detail"]["order_quantity"] == 200.0
    assert out["detail"]["available"] == 20.0
    assert out["detail"]["demand_source"] == "CUSTOMER_ORDER_QUANTITY"
    assert capabilities_ext.B2_METRIC_HANDLERS["metric-shortage-qty"] == "metric.shortage-qty.real"


def test_real_b2_object_reaches_d2(monkeypatch):
    def rows(sql, params):
        if "customer_orders" in sql:
            return [{"order_id": params[0], "item_id": "FG_A100", "quantity": 200}]
        return [{"available_qty": 20}]

    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    resolver = _B2Resolver()
    resolver.object_id = "metric-shortage-qty"
    monkeypatch.setattr(asset_resolver, "configured", lambda: resolver)
    monkeypatch.setattr(capabilities_ext, "_c1_rows", rows)
    token = authorization.set(_Auth())
    try:
        ctx: dict = {}
        env = {
            "task_id": "tsk_real_b2_metric",
            "capability_type": "BASIC_METRIC",
            "target": {"asset_id": "a" * 32},
            "payload": {"order_id": "SO1002"},
            "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
        }
        d1._c_asset(env, ctx)
        assert ctx["asset"]["b2_object_id"] == "metric-shortage-qty"
        assert ctx["asset"]["handler_ref"] == "metric.shortage-qty.real"
        out = d2.dispatch({"envelope": env, "asset": ctx["asset"], "limit": 100,
                           "timeout_ms": 5000, "obligations": []})
        assert out["status"] == "SUCCESS"
        assert out["data"]["value"] == 180.0
    finally:
        authorization.reset(token)
