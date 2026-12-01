"""R19: independent orders through fg_api -> E -> D -> repository SQL data.

Invoke with scripts/check_fg_integrated_orders.py for isolated module paths/stores.
F/G identity, authorization and event callbacks are fixtures, not production IAM.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest
import uuid
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

if os.getenv("FG_INTEGRATED_ORDERS_TEST") != "1":
    raise unittest.SkipTest(
        "use check_fg_integrated_orders.py for isolated data; "
        "set FG_INTEGRATED_ORDERS_TEST=1 only with that fixture"
    )

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import scenario, store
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
            assert scenario.use_upstream(), (
                "integrated orders require the repository SQL fixture; "
                f"selected data source: {scenario.source()}"
            )
            for service in (SERVICE, CAPACITY_SERVICE):
                store.save_release(service, VERSION, "INTERNAL_APPLICATION", {}, "2026-11-23T00:00:00Z")
            yield client, calls, denied


def invoke(plane, order, key=None, who="orders-user"):
    return invoke_service(plane, SERVICE, {"order_id": order}, key=key, who=who)


def invoke_service(plane, service, arguments, *, key=None, who="orders-user", version=VERSION):
    return plane[0].post("/internal/v1/service-executions", json={
        "service_ref": {"service_id": service, "version": version},
        "channel": "INTERNAL_APPLICATION", "arguments": arguments,
        "correlation_context": {"turn_id": "orders-turn", "application_release_id": "orders-release",
                                "assistant_message_id": "orders-message", "tool_call_id": "orders-call"},
    }, headers={"Authorization": "Bearer integrated-orders-test-only",
                "X-Delegation-Token": who,
                "X-Request-ID": f"integrated-orders-{uuid.uuid4().hex}",
                "X-Invocation-Purpose": "application_turn",
                "Idempotency-Key": key or uuid.uuid4().hex})


def test_integrated_order_fixture_contains_distinct_sql_rows(plane):
    from contextlib import closing

    with closing(scenario.connect()) as db:
        rows = db.execute(
            "SELECT order_id, item_id, quantity FROM customer_orders "
            "WHERE order_id IN (?, ?) ORDER BY order_id",
            ("SO1002", "SO1003"),
        ).fetchall()
    assert [tuple(row) for row in rows] == [
        ("SO1002", "FG_A100", 200),
        ("SO1003", "FG_B200", 120),
    ]


def test_so1003_uses_its_own_inventory_and_date(plane):
    response = invoke(plane, "SO1003")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SUCCESS", body
    assert body["result"]["gap"] == 0
    assert body["result"]["can_commit"] is True
    assert body["result"]["earliest"][:10] == "2026-04-08"
    assert len(body["step_executions"]) == 5
    assert body["service_execution_id"]
    assert body["dependency_snapshot_ref"]
    assert all(step["step_id"] for step in body["step_executions"])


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
               "X-Delegation-Token": "orders-user", "X-Request-ID": "integrated-orders-lookup-1",
               "X-Invocation-Purpose": "execution_recovery"}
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
               "X-Request-ID": "integrated-orders-cancel-1",
               "X-Invocation-Purpose": "execution_cancel", "Idempotency-Key": uuid.uuid4().hex}
    before = sum(url.endswith("usage-events") for url, _ in plane[1])
    first = plane[0].post(f"/internal/v1/service-executions/{target}/cancel", json={"reason": "user_stop"}, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "ALREADY_TERMINAL"
    plane[2].add("service.invoke")
    try:
        denied = plane[0].post(f"/internal/v1/service-executions/{target}/cancel", json={"reason": "user_stop"}, headers=headers)
        assert denied.status_code == 403, denied.text
        assert sum(url.endswith("usage-events") for url, _ in plane[1]) == before
    finally:
        plane[2].clear()



def test_asset_impact_excludes_retired_versions_with_release_records(plane):
    from app import e

    service = "svc.test.impact-lifecycle"
    asset = "asset:test.impact-lifecycle"
    published, retired = "1.0.0", "2.0.0"
    channel = "INTERNAL_APPLICATION"
    for version in (published, retired):
        definition = {
            **e.detail(SERVICE, VERSION),
            "service_id": service,
            "version": version,
            "dependencies": {"assets": [asset]},
        }
        store.save_service(definition, "2026-11-23T00:00:00Z")
        e.publish(service, version, channel)
    e.retire(service, retired, force=True)
    assert store.released_on(service, retired, channel)

    assert e.impact(asset) == {
        "asset_id": asset,
        "affected": [{
            "service_id": service, "version": published,
            "status": "PUBLISHED", "channels": [channel],
        }],
        "count": 1,
        "risk": "HIGH",
    }

    e.retire(service, published, force=True)
    assert e.impact(asset) == {
        "asset_id": asset, "affected": [], "count": 0, "risk": "LOW",
    }



@pytest.mark.parametrize("channel", [None, "INTERNAL_APPLICATION"])
def test_native_e_http_rejects_retired_service_version(plane, monkeypatch, channel):
    from app import d, e
    from app.api import app as native_app

    version = "98.0.0"
    definition = {**e.detail(SERVICE, VERSION), "version": version}
    store.save_service(definition, "2026-11-23T00:00:00Z")
    e.publish(SERVICE, version, "INTERNAL_APPLICATION")
    e.retire(SERVICE, version, force=True)
    assert store.released_on(SERVICE, version, "INTERNAL_APPLICATION")

    def unexpected_dispatch(*args, **kwargs):
        pytest.fail("E dispatched a D task for a retired service version")

    monkeypatch.setattr(d, "handle", unexpected_dispatch)
    request = {"input": {"order_id": "SO1003"}}
    if channel is not None:
        request["channel"] = channel
    client = TestClient(native_app)
    try:
        response = client.post(f"/e/v1/services/{SERVICE}/versions/{version}/invoke", json=request)
    finally:
        client.close()
    assert response.status_code == 422, response.text
    error = response.json()["detail"]["error"]
    assert error["code"] == "CAPABILITY_UNAVAILABLE"
    assert error["retryable"] is False
    assert e.detail(SERVICE, version)["version"] == version



def test_overtime_rate_distinguishes_unknown_zero_and_over_limit(plane):
    from contextlib import closing

    work_center = "WC_SMT_01"
    arguments = {"work_center": work_center, "load_hours": 20, "overtime_hours": 2}
    with closing(scenario.connect()) as db:
        row = db.execute(
            "SELECT overtime_cost_rate FROM work_centers WHERE wc_id = ?", (work_center,),
        ).fetchone()
        assert row is not None and row[0] is None

        try:
            for rate, cost, allowed in ((None, None, None), (0, 0, True), (600, 1200, False)):
                with db:
                    db.execute(
                        "UPDATE work_centers SET overtime_cost_rate = ? WHERE wc_id = ?",
                        (rate, work_center),
                    )
                response = invoke_service(plane, CAPACITY_SERVICE, arguments)
                assert response.status_code == 200, response.text
                body = response.json()
                assert body["status"] == "SUCCESS", body
                result = body["result"]
                assert result["capacity"] == pytest.approx(14.4)
                assert result["overloaded"] is True
                assert result["overtime_cost"] == cost
                assert result["overtime_ok"] is allowed
                if rate is None:
                    assert "overtime_cost_rate" in result["overtime_missing"]
                else:
                    assert result["overtime_missing"] is None
                assert len(body["step_executions"]) == 4
                assert body["service_execution_id"]
                assert body["dependency_snapshot_ref"]
        finally:
            with db:
                db.execute(
                    "UPDATE work_centers SET overtime_cost_rate = ? WHERE wc_id = ?",
                    (row[0], work_center),
                )



@pytest.mark.parametrize("lifecycle", ["unknown", "registered", "retired"])
def test_fg_rejects_unavailable_version_without_dispatch(plane, monkeypatch, lifecycle):
    from app import d, e

    version = {"unknown": "99.0.1", "registered": "99.0.2", "retired": "99.0.3"}[lifecycle]
    if lifecycle != "unknown":
        definition = {**e.detail(SERVICE, VERSION), "version": version}
        store.save_service(definition, "2026-11-23T00:00:00Z")
        if lifecycle == "retired":
            e.publish(SERVICE, version, "INTERNAL_APPLICATION")
            e.retire(SERVICE, version, force=True)
            assert store.released_on(SERVICE, version, "INTERNAL_APPLICATION")

    def unexpected_dispatch(*args, **kwargs):
        pytest.fail(f"the {lifecycle} version dispatched a D task")

    _, calls, _ = plane
    before = len(calls)
    with monkeypatch.context() as guard:
        guard.setattr(d, "handle", unexpected_dispatch)
        response = invoke_service(plane, SERVICE, {"order_id": "SO1003"}, version=version)
    assert response.status_code == 503, response.text
    body = response.json()
    assert set(body) == {"request_id", "error"}, body
    assert body["error"]["code"] == "CAPABILITY_UNAVAILABLE"
    assert body["error"]["retryable"] is False
    assert not any(url.endswith(("audit-events", "usage-events")) for url, _ in calls[before:])

    active = invoke(plane, "SO1003")
    assert active.status_code == 200, active.text
    assert active.json()["status"] == "SUCCESS"
    assert active.json()["result"]["gap"] == 0


@pytest.mark.parametrize("callback_path", ["identity/introspect", "authorization/check"])
def test_callback_timeout_does_not_dispatch_or_claim_service_request(plane, monkeypatch, callback_path):
    from app import d

    _, calls, _ = plane
    original_callback = httpx.post.side_effect
    attempts = []

    def timeout_callback(url, **kwargs):
        if url.endswith(callback_path):
            attempts.append(url)
            raise httpx.ReadTimeout("fixture callback timed out")
        return original_callback(url, **kwargs)

    def unexpected_dispatch(*args, **kwargs):
        pytest.fail("a request with a timed-out authorization callback dispatched a D task")

    key = uuid.uuid4().hex
    before = len(calls)
    with monkeypatch.context() as guard, patch("app.fg_api.httpx.post", side_effect=timeout_callback):
        guard.setattr(d, "handle", unexpected_dispatch)
        response = invoke(plane, "SO1003", key)
    assert len(attempts) == 1
    assert response.status_code == 504, response.text
    error = response.json()["error"]
    assert error["code"] == "EXECUTION_TIMEOUT"
    assert error["retryable"] is True
    assert not any(url.endswith(("audit-events", "usage-events")) for url, _ in calls[before:])

    recovered = invoke(plane, "SO1003", key)
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["status"] == "SUCCESS"
    assert recovered.json()["result"]["gap"] == 0


def test_asset_discovery_respects_domain_before_pagination(plane):
    client, calls, _ = plane
    headers = {
        "Authorization": "Bearer integrated-orders-test-only",
        "X-Delegation-Token": "orders-user",
        "X-Request-ID": "integrated-orders-discover-1",
        "X-Invocation-Purpose": "application_configuration",
    }

    def discover(domain, cursor=None, query=""):
        body = {"domain_ref": domain, "limit": 1, "query": query}
        if cursor is not None:
            body["cursor"] = cursor
        response = client.post("/internal/v1/assets/discover", json=body, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    before = len(calls)
    assert discover("unrelated") == {"items": [], "next_cursor": None}
    assert not any(url.endswith("authorization/check") for url, _ in calls[before:])

    first = discover("supply")
    assert [row["asset_id"] for row in first["items"]] == ["inventory-policy"]
    assert first["next_cursor"] == "1"

    second = discover("supply", first["next_cursor"])
    assert [row["asset_id"] for row in second["items"]] == ["chip-gap-metric"]
    assert second["next_cursor"] is None

    by_id = discover("supply", query="  CHIP-GAP-METRIC  ")
    assert by_id == discover("supply", query="不纳入替代料")
    assert [row["asset_id"] for row in by_id["items"]] == ["chip-gap-metric"]
    assert by_id["next_cursor"] is None
    assert discover("unrelated", query="CHIP-GAP-METRIC") == {"items": [], "next_cursor": None}
