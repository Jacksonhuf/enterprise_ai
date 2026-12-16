"""#391 验收测试：TaskEnvelope vNext、正式模式禁 Mock 回退、证据补全、篡改拒绝。

运行：
    PYTHONPATH=<repo>/ontoexec python -m pytest ontoexec/tests/test_issue391_taskenvelope.py -q
"""
from __future__ import annotations

import json
import uuid

import pytest

from app import d, resolver
from app.adapters import internal_c2
from app.errors import DeError


def _env(**over):
    base = {
        "task_id": f"tsk_391_{uuid.uuid4().hex[:12]}",
        "capability_type": "BASIC_RULE",
        "target": {"asset_id": "asset:supplychain.finished_item"},
        "payload": {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 120, "min_batch": 100}},
        "correlation_context": {"request_id": "req_391"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    base.update(over)
    return base


@pytest.fixture(autouse=True)
def _mock_mode(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    resolver.reset()
    yield
    resolver.reset()


def test_plan_and_step_are_recorded_in_evidence():
    env = _env(plan={"plan_id": "plan_391", "revision": 2},
               step={"step_id": "step_a", "index": 1})
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"

    from app import store
    ev = store.get_evidence(result["evidence_ref"])
    assert ev["plan_ref"] == {"plan_id": "plan_391", "revision": 2}
    assert ev["step_ref"] == {"step_id": "step_a", "index": 1}
    for key in ("provider", "config_ref", "query_digest", "asset"):
        assert ev.get(key), f"evidence 缺少 {key}"
    assert "digest" in ev["asset"], "asset 应包含 digest 键（A4 模式有值，本地资产为 null）"


def test_plan_step_key_is_echoed_in_evidence():
    env = _env(correlation_context={"request_id": "req_391", "plan_step_key": "step_a:dc1"})
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"
    from app import store
    ev = store.get_evidence(result["evidence_ref"])
    assert ev["plan_step_key"] == "step_a:dc1"


def test_plan_step_key_accepts_fg_shape():
    """F/G PR #398 实际发送的形态：correlation_context.plan_step_key = "service"。"""
    env = _env(correlation_context={"request_id": "turn-abc", "plan_step_key": "service"})
    result, status = d.handle(env)
    assert status == 200 and result["status"] == "SUCCESS"
    from app import store
    ev = store.get_evidence(result["evidence_ref"])
    assert ev["plan_step_key"] == "service"


def test_fg_correlation_fields_are_preserved():
    correlation = {
        "request_id": "req_391",
        "application_id": "app-1",
        "execution_namespace": "svc-1",
        "application_release_id": "release-1",
        "turn_id": "turn-1",
        "assistant_message_id": "message-1",
        "tool_call_id": "tool-1",
        "plan_step_key": "service",
    }
    result, status = d.handle(_env(correlation_context=correlation))
    assert status == 200 and result["status"] == "SUCCESS"
    from app import store
    ev = store.get_evidence(result["evidence_ref"])
    assert ev["correlation"] == correlation


def test_unknown_envelope_field_is_rejected():
    result, status = d.handle(_env(unexpected_field=1))
    assert status >= 400
    assert result["status"] == "FAILED"
    assert (result.get("error") or {}).get("code") == "INVALID_REQUEST"


def test_formal_mode_forbids_mock_fallback(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "http")
    monkeypatch.setenv("DE_C2_URL", "http://127.0.0.1:9")
    resolver.reset()

    result, status = d.handle(_env(capability_type="BASIC_METRIC",
                                   payload={"metric_ref": "metric.inventory.available",
                                            "item": "FG_A100", "plant": "PLANT1"}))
    assert result["status"] == "FAILED"
    message = json.dumps(result.get("error") or {}, ensure_ascii=False)
    assert "禁止 Mock 回退" in message or "EXECUTION_ERROR" in message
    assert status >= 400


def test_mock_mode_still_allows_internal_c2():
    adapter = internal_c2()
    out = adapter.execute({"entity_type": "Inventory",
                           "filters": [{"property": "itemId", "operator": "eq", "value": "FG_A100"}]}, {})
    assert out["row_count"] >= 1


def test_http_mode_requires_url_at_startup(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "http")
    monkeypatch.delenv("DE_C2_URL", raising=False)
    resolver.reset()
    with pytest.raises(RuntimeError):
        resolver.validate_config()


def test_unknown_mode_is_rejected(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "prod")
    resolver.reset()
    with pytest.raises(RuntimeError):
        resolver.c2()


def test_tampered_capability_is_rejected():
    result, status = d.handle(_env(capability_type="VIDEO_ANALYSIS"))
    assert status >= 400
    assert (result.get("error") or {}).get("code") == "CAPABILITY_UNAVAILABLE"


def test_tampered_asset_is_rejected():
    result, status = d.handle(_env(target={"asset_id": "asset:not.exists"}))
    assert status >= 400
    assert (result.get("error") or {}).get("code") == "ASSET_UNAVAILABLE"


def test_idempotent_same_task():
    env = _env(task_id=f"tsk_391_idem_{uuid.uuid4().hex[:8]}")
    first, _ = d.handle(env)
    second, _ = d.handle(env)
    assert first["execution_id"] == second["execution_id"]
