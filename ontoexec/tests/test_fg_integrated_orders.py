"""R19: independent orders through fg_api -> E -> D -> repository SQL data.

Invoke with scripts/check_fg_integrated_orders.py for isolated module paths/stores.
F/G identity, authorization and event callbacks are fixtures, not production IAM.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import uuid
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

if os.getenv("FG_INTEGRATED_ORDERS_TEST") != "1":
    pytest.skip("use check_fg_integrated_orders.py for isolated data", allow_module_level=True)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import store
from app.fg_api import app

SERVICE = "svc.scenario.rush-insert"
CAPACITY_SERVICE = "svc.scenario.capacity-bottleneck"
VERSION = "1.0.0"


@pytest.fixture(scope="module")
def plane():
    calls = []
    denied = set()

    def callback(url, **kwargs):
        body = kwargs.get("json") or {}
        calls.append((url, body))
        if url.endswith("identity/introspect"):
            payload = {"active": True, "principal_context": {
                "tenant_id": "42", "actor_user_id": kwargs["headers"]["X-Delegation-Token"],
                "application_id": "orders-app", "turn_id": "orders-turn",
            }}
        elif url.endswith("authorization/check"):
            payload = {"decision": "DENY" if body.get("action") in denied else "ALLOW",
                       "policy_revision": "orders-fixture-v1"}
        elif url.endswith(("audit-events", "usage-events")):
            payload = {"event_id": body["event_id"], "receipt_status": "ACCEPTED"}
        else:
            raise AssertionError(f"unexpected outbound request: {url}")
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    # Only callbacks are replaced; E, D, SQL reads, evidence and idempotency run normally.
    with patch("app.fg_api.httpx.post", side_effect=callback):
        with TestClient(app) as client:
            for service in (SERVICE, CAPACITY_SERVICE):
                store.save_release(service, VERSION, "INTERNAL_APPLICATION", {}, "2026-11-23T00:00:00Z")
            yield client, calls, denied


def invoke(plane, order, key=None, who="orders-user"):
    return invoke_service(plane, SERVICE, {"order_id": order}, key=key, who=who)


def invoke_service(plane, service, arguments, *, key=None, who="orders-user"):
    return plane[0].post("/internal/v1/service-executions", json={
        "service_ref": {"service_id": service, "version": VERSION},
        "channel": "INTERNAL_APPLICATION", "arguments": arguments,
        "correlation_context": {"turn_id": "orders-turn", "application_release_id": "orders-release",
                                "assistant_message_id": "orders-message", "tool_call_id": "orders-call"},
    }, headers={"Authorization": "Bearer integrated-orders-test-only",
                "X-Delegation-Token": who,
                "X-Invocation-Purpose": "application_turn",
                "Idempotency-Key": key or uuid.uuid4().hex})


def test_so1003_uses_its_own_inventory_and_date(plane):
    response = invoke(plane, "SO1003")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SUCCESS", body
    assert body["result"]["gap"] == 0
    assert body["result"]["can_commit"] is True
    assert body["result"]["earliest"][:10] == "2026-04-08"
    assert len(body["step_executions"]) == 5
    assert body["evidence_refs"]


def test_so1002_does_not_reuse_so1003_result(plane):
    response = invoke(plane, "SO1002")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SUCCESS", body
    assert body["result"]["gap"] == 180
    assert body["result"]["can_commit"] is False
    assert body["result"]["earliest"][:10] == "2026-04-12"


def test_unknown_order_does_not_generate_success(plane):
    response = invoke(plane, "SO1999")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "EMPTY", body
    assert body["result"] is None


def test_same_key_different_order_conflicts(plane):
    key = uuid.uuid4().hex
    first = invoke(plane, "SO1003", key)
    assert first.status_code == 200
    replay = invoke(plane, "SO1003", key)
    assert replay.json() == first.json()
    conflict = invoke(plane, "SO1002", key)
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert conflict.json()["error"]["retryable"] is False


def test_revoked_service_does_not_execute_or_emit_usage(plane):
    _, calls, denied = plane
    denied.add("service.invoke")
    before = sum(url.endswith("usage-events") for url, _ in calls)
    try:
        response = invoke(plane, "SO1003")
        assert response.status_code == 403, response.text
        assert sum(url.endswith("usage-events") for url, _ in calls) == before
    finally:
        denied.clear()


def test_cached_replay_rechecks_current_service_authorization(plane):
    _, calls, denied = plane
    key = uuid.uuid4().hex
    first = invoke(plane, "SO1003", key)
    assert first.status_code == 200
    assert first.json()["status"] == "SUCCESS"
    denied.add("service.invoke")
    before = sum(url.endswith("usage-events") for url, _ in calls)
    try:
        replay = invoke(plane, "SO1003", key)
        assert replay.status_code == 403, replay.text
        assert replay.json()["error"]["code"] == "AUTHORIZATION_DENIED"
        assert sum(url.endswith("usage-events") for url, _ in calls) == before
    finally:
        denied.clear()


def test_two_callers_same_key_do_not_reuse_d_step_results(plane):
    key = uuid.uuid4().hex
    first = invoke(plane, "SO1002", key, who="orders-user")
    second = invoke(plane, "SO1003", key, who="other-user")
    assert first.status_code == second.status_code == 200
    assert first.json()["result"]["gap"] == 180
    assert second.json()["result"]["gap"] == 0, second.text
    first_steps = {step["execution_id"] for step in first.json()["step_executions"]}
    second_steps = {step["execution_id"] for step in second.json()["step_executions"]}
    assert first_steps.isdisjoint(second_steps)


def test_completed_service_lookup_rechecks_permission_without_reexecuting(plane):
    from app.fg_idempotency import request_digest
    import json

    _, calls, denied = plane
    key = uuid.uuid4().hex
    first = invoke(plane, "SO1003", key)
    assert first.status_code == 200 and first.json()["status"] == "SUCCESS"
    headers = {"Authorization": "Bearer integrated-orders-test-only",
               "X-Delegation-Token": "orders-user", "X-Invocation-Purpose": "execution_recovery"}
    body = {"operation": "SERVICE_EXECUTION", "idempotency_key": key,
            "request_digest": request_digest(json.loads(first.request.content))}
    before = sum(url.endswith("usage-events") for url, _ in calls)
    recovered = plane[0].post("/internal/v1/execution-requests/lookup", json=body, headers=headers)
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["state"] == "COMPLETED"
    assert recovered.json()["service_result"] == first.json()
    denied.add("service.invoke")
    try:
        blocked = plane[0].post("/internal/v1/execution-requests/lookup", json=body, headers=headers)
        assert blocked.status_code == 403, blocked.text
        assert "service_result" not in blocked.json()
        assert sum(url.endswith("usage-events") for url, _ in calls) == before
    finally:
        denied.clear()


def test_service_runtime_binds_running_and_completed_cancel(plane, monkeypatch):
    from app import e
    from app.fg_in_flight import record_by_id

    original = e.invoke
    running_ids = []

    def invoke_and_inspect(*args, **kwargs):
        target = kwargs["correlation"]["execution_namespace"]
        row = record_by_id(target)
        assert row["owner"] == {"tenant_id": "42", "actor_user_id": "orders-user", "application_id": "orders-app"}
        assert row["resource"] == {"type": "SERVICE", "id": SERVICE, "actions": ["service.invoke"]}
        running_ids.append(target)
        return original(*args, **kwargs)

    monkeypatch.setattr(e, "invoke", invoke_and_inspect)
    response = invoke(plane, "SO1003")
    assert response.status_code == 200 and response.json()["status"] == "SUCCESS"
    assert len(running_ids) == 1
    target = running_ids[0]
    assert record_by_id(target) is None
    headers = {"Authorization": "Bearer integrated-orders-test-only", "X-Delegation-Token": "orders-user",
               "X-Invocation-Purpose": "execution_cancel", "Idempotency-Key": uuid.uuid4().hex}
    before = sum(url.endswith("usage-events") for url, _ in plane[1])
    first = plane[0].post(f"/internal/v1/service-executions/{target}/cancel", json={}, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "NO_OP_ALREADY_COMPLETED"
    plane[2].add("service.invoke")
    try:
        denied = plane[0].post(f"/internal/v1/service-executions/{target}/cancel", json={}, headers=headers)
        assert denied.status_code == 403, denied.text
        assert sum(url.endswith("usage-events") for url, _ in plane[1]) == before
    finally:
        plane[2].clear()


def test_missing_overtime_rate_is_preserved_in_fg_result(plane):
    # The checked-in SQL row for WC_SMT_01 has a NULL overtime_cost_rate.
    response = invoke_service(
        plane, CAPACITY_SERVICE,
        {"work_center": "WC_SMT_01", "load_hours": 20, "overtime_hours": 2},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SUCCESS", body
    result = body["result"]
    assert result["capacity"] == pytest.approx(14.4)
    assert result["overloaded"] is True
    assert result["overtime_cost"] is None
    assert result["overtime_ok"] is None
    assert "overtime_cost_rate" in result["overtime_missing"]
    assert len(body["step_executions"]) == 4
    assert body["evidence_refs"]
