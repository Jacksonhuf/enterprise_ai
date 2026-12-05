"""#391 故障注入：C2 / G1 不可用、A4 失联时是否 fail-closed（不搞假数据）。"""
from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import d, resolver


class _Fail500(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        self.send_response(500)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"error":{"code":"INTERNAL"}}')

    def do_GET(self):  # noqa: N802
        self.send_response(500)
        self.end_headers()

    def log_message(self, *a):  # 静默
        pass


@pytest.fixture()
def dead_http():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Fail500)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _env(cap="RELATIONAL_SEMANTIC_QUERY", **over):
    base = {
        "task_id": f"tsk_391_fault_{uuid.uuid4().hex[:12]}",
        "capability_type": cap,
        "target": {"asset_id": "asset:supplychain.customer_order"},
        "payload": {"entity_type": "CustomerOrder", "filters": []},
        "execution_options": {"limit": 5},
        "correlation_context": {"request_id": "req_fault"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    base.update(over)
    return base


def test_c2_unavailable_fails_closed(monkeypatch, dead_http):
    monkeypatch.setenv("DE_C2_MODE", "http")
    monkeypatch.setenv("DE_C2_URL", dead_http)
    monkeypatch.setenv("DE_G1_MODE", "mock")
    resolver.reset()

    result, status = d.handle(_env())
    assert result["status"] == "FAILED"
    assert result["data"] is None
    assert status >= 400
    assert (result.get("error") or {}).get("code")


def test_g1_unavailable_fails_closed(monkeypatch, dead_http):
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "http")
    monkeypatch.setenv("DE_G1_URL", dead_http)
    resolver.reset()

    result, status = d.handle(_env())
    assert result["status"] == "FAILED"
    assert status >= 400
    assert (result.get("error") or {}).get("code") == "AUTHORIZATION_DENIED"


def test_a4_unreachable_does_not_fall_back_to_local_assets(monkeypatch):
    """DE_A4_MODE=abc 且 A4 不可达时，不能悄悄用本地 assets.json 兜底。"""
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "abc")
    monkeypatch.setenv("DE_A4_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("DE_ABC_SERVICE_TOKEN", "test-token")
    resolver.reset()

    from types import SimpleNamespace

    from app import fg_context

    auth = SimpleNamespace(headers={"Authorization": "Bearer test-token"})
    token = fg_context.authorization.set(auth)
    try:
        result, status = d.handle(_env(capability_type="BASIC_RULE",
                                       payload={"rule_ref": "rule.moq.min_batch",
                                                "inputs": {"qty": 120, "min_batch": 100}},
                                       target={"asset_id": "a" * 32}))
    finally:
        fg_context.authorization.reset(token)

    assert result["status"] == "FAILED", "A4 不可达时不得用本地资产返回成功"
    assert result["data"] is None
    assert status >= 400
    assert (result.get("error") or {}).get("code") in (
        "ASSET_UNAVAILABLE", "EXECUTION_ERROR", "INVALID_REQUEST", "CAPABILITY_UNAVAILABLE")


def test_a4_mode_without_trusted_context_is_rejected(monkeypatch):
    """DE_A4_MODE=abc 但没有受信上下文时，直接拒绝，不回退本地资产。"""
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "abc")
    monkeypatch.setenv("DE_A4_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("DE_ABC_SERVICE_TOKEN", "test-token")
    resolver.reset()

    result, status = d.handle(_env(target={"asset_id": "a" * 32}))
    assert result["status"] == "FAILED"
    assert (result.get("error") or {}).get("code") in (
        "ASSET_UNAVAILABLE", "INVALID_REQUEST")

def test_g1_denies_unknown_role(monkeypatch):
    """G1 mock 对没有角色的人应拒绝，而不是放行。"""
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    resolver.reset()

    result, status = d.handle(_env(principal_context={"user_id": "nobody", "roles": []}))
    assert result["status"] == "FAILED"
    assert (result.get("error") or {}).get("code") == "AUTHORIZATION_DENIED"


def test_a4_http_500_fails_closed(monkeypatch, dead_http):
    """A4 返回 500 时不得回退本地资产。"""
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "abc")
    monkeypatch.setenv("DE_A4_URL", dead_http)
    monkeypatch.setenv("DE_ABC_SERVICE_TOKEN", "test-token")
    resolver.reset()

    from types import SimpleNamespace

    from app import fg_context

    token = fg_context.authorization.set(SimpleNamespace(headers={"Authorization": "Bearer x"}))
    try:
        result, status = d.handle(_env(target={"asset_id": "a" * 32},
                                       capability_type="BASIC_RULE",
                                       payload={"rule_ref": "rule.moq.min_batch",
                                                "inputs": {"qty": 120, "min_batch": 100}}))
    finally:
        fg_context.authorization.reset(token)

    assert result["status"] == "FAILED"
    assert result["data"] is None
    assert (result.get("error") or {}).get("code") in (
        "CAPABILITY_UNAVAILABLE", "ASSET_UNAVAILABLE", "EXECUTION_ERROR")


def test_idempotency_conflict_on_changed_payload(monkeypatch):
    """同 task_id 换内容必须 409，而不是覆盖原任务。"""
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    resolver.reset()

    env = _env(capability_type="BASIC_RULE",
               payload={"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 120, "min_batch": 100}})
    first, _ = d.handle(env)
    assert first["status"] == "SUCCESS"

    changed = dict(env)
    changed["payload"] = {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 999, "min_batch": 100}}
    second, status = d.handle(changed)
    assert status == 409
    assert (second.get("error") or {}).get("code") == "IDEMPOTENCY_CONFLICT"


def test_plan_step_key_rejects_bad_characters(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    resolver.reset()

    result, status = d.handle(_env(correlation_context={"request_id": "r",
                                                        "plan_step_key": "bad key with spaces"}))
    assert status >= 400
    assert (result.get("error") or {}).get("code") == "INVALID_REQUEST"
