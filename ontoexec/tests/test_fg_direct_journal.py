"""Direct requests retain uncertainty until a trusted completion is saved."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api, fg_idempotency as ids, fg_in_flight as journal

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1",
         "application_release_id": "release1", "turn_id": "turn1"}
BODY = {
    "capability_type": "BASIC_METRIC",
    "target": {"asset_id": "metric-1"},
    "payload": {"parameters": {"private": 1}},
    "correlation_context": {
        "turn_id": "turn1",
        "application_release_id": "release1",
        "assistant_message_id": "message1",
        "tool_call_id": "tool1",
    },
    "principal_context": OWNER,
}
RESULT = {"status": "SUCCESS", "execution_id": "exe-1", "data": {"value": 7}}
FORMAL_RESULT = {
    "execution_id": "exe-1",
    "status": "SUCCESS",
    "result": {"value": 7},
    "actual_dependencies": [],
    "evidence_ref": {"execution_id": "exe-1"},
    "error": None,
}


def headers(purpose="application_turn", key="key-1"):
    return {"Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
            "X-Request-ID": "direct-journal-1",
            "X-Invocation-Purpose": purpose, "Idempotency-Key": key}


@pytest.fixture
def plane(tmp_path, monkeypatch):
    for module in (config, ids, fg_api):
        monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_ASYNC_TASKS", "0")
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("DE_FG_URL", "http://fg-fixture.invalid")
    principal, denied, checks = dict(OWNER), set(), []

    def callback(url, **kwargs):
        if url.endswith("identity/introspect"):
            data = {"active": True, "principal_context": principal}
        elif url.endswith("authorization/check"):
            action = kwargs["json"]["action"]
            checks.append(action)
            data = {"decision": "DENY" if action in denied else "ALLOW"}
        elif url.endswith(("audit-events", "usage-events")):
            data = {
                "event_id": kwargs["json"]["event_id"],
                "receipt_status": "ACCEPTED",
            }
        else:
            raise AssertionError(url)
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    with patch("app.fg_api.store.init"), patch("app.fg_api.ensure_data_plane"), \
            patch("app.fg_api.store.get_task", return_value=None), \
            patch("app.fg_api.httpx.post", side_effect=callback), \
            patch("app.fg_api.d.handle", return_value=(RESULT, 200)) as execute:
        yield principal, denied, checks, execute


def run(client, body=BODY, key="key-1"):
    return client.post("/internal/v1/executions", json=body, headers=headers(key=key))


def bound_body(principal, release="release1", turn="turn1"):
    return {
        **BODY,
        "principal_context": dict(principal),
        "correlation_context": {
            **BODY["correlation_context"],
            "turn_id": turn,
            "application_release_id": release,
        },
    }


def test_receipt_precedes_direct_dispatch_and_completion_clears_it(plane):
    target = ids.direct_request_id_for(OWNER, "key-1")

    def execute(env):
        row = journal.record_by_id(target)
        assert row == {"owner": ids.principal_binding(OWNER), "operation": "DIRECT_EXECUTION",
                       "kind": "DIRECT_REQUEST", "state": "RUNNING",
                       "resource": {"type": "ASSET", "id": "metric-1", "actions": ["execution.invoke", "asset.context.read"]}}
        assert "payload" not in row
        return RESULT, 200

    plane[3].side_effect = execute
    with TestClient(fg_api.app) as client:
        first = run(client)
        assert first.status_code == 200 and first.json() == FORMAL_RESULT
        assert run(client).json() == FORMAL_RESULT
        assert journal._load() == {}
    assert plane[3].call_count == 1


@pytest.mark.parametrize("failure", ["exception", "http_error", "save_failure"])
def test_unconfirmed_direct_result_keeps_receipt_and_blocks_replay(plane, failure):
    if failure == "exception":
        plane[3].side_effect = RuntimeError("lost downstream response")
    if failure == "http_error":
        plane[3].return_value = ({"status": "FAILED"}, 502)
    with TestClient(fg_api.app, raise_server_exceptions=False) as client:
        if failure == "save_failure":
            with patch("app.fg_api.save_completed", side_effect=OSError("disk full")):
                response = run(client)
        else:
            response = run(client)
        assert response.status_code == (502 if failure == "http_error" else 500)
        row = journal.record_by_id(ids.direct_request_id_for(OWNER, "key-1"))
        assert row["state"] == "UNCERTAIN"
        retry = run(client)
        assert retry.status_code == 409, retry.text
        assert set(retry.json()["error"]) == {"code", "message", "retryable"}
        lookup = client.post(
            "/internal/v1/execution-requests/lookup",
            json={
                "operation": "DIRECT_EXECUTION",
                "idempotency_key": "key-1",
                "request_digest": ids.request_digest(BODY),
            },
            headers=headers("execution_recovery"),
        )
        assert lookup.status_code == 200
        assert lookup.json()["state"] == "UNKNOWN"
        assert lookup.json()["safe_to_resubmit_same_key"] is False
    assert plane[3].call_count == 1


def test_journal_failure_does_not_dispatch(plane):
    with TestClient(fg_api.app, raise_server_exceptions=False) as client:
        with patch("app.fg_in_flight._save", side_effect=OSError("journal disk full")):
            assert run(client).status_code == 500
    plane[3].assert_not_called()


@pytest.mark.parametrize("action", ["execution.invoke", "asset.context.read"])
def test_metric_authorization_precedes_fresh_and_cached_dispatch(plane, action):
    with TestClient(fg_api.app) as client:
        plane[1].add(action)
        assert run(client).status_code == 403
        plane[3].assert_not_called()
        plane[1].clear()
        assert run(client).status_code == 200
        plane[1].add(action)
        assert run(client).status_code == 403
    assert plane[3].call_count == 1


def test_direct_restart_blocks_even_if_release_or_turn_changes(plane):
    target = ids.direct_request_id_for(OWNER, "key-1")
    journal._save({target: {"owner": ids.principal_binding(OWNER), "operation": "DIRECT_EXECUTION",
                           "kind": "DIRECT_REQUEST", "state": "RUNNING",
                           "resource": {"type": "ASSET", "id": "metric-1", "actions": ["execution.invoke", "asset.context.read"]}}})
    with TestClient(fg_api.app) as client:
        assert journal.record_by_id(target)["state"] == "INTERRUPTED"
        assert run(client).status_code == 409
        plane[0].update(application_release_id="release2", turn_id="turn2")
        assert run(
            client,
            body=bound_body(plane[0], release="release2", turn="turn2"),
        ).status_code == 409
        lookup = client.post("/internal/v1/execution-requests/lookup", json={
            "operation": "DIRECT_EXECUTION", "idempotency_key": "key-1", "request_digest": ids.request_digest(BODY)},
            headers=headers("execution_recovery"))
        assert lookup.json() == {"operation": "DIRECT_EXECUTION", "state": "UNKNOWN", "safe_to_resubmit_same_key": False}
        # Request IDs are never exposed or accepted as eventual execution IDs.
        cancel = client.post(f"/internal/v1/executions/{target}/cancel", json={"reason": "user_stop"}, headers=headers("execution_cancel"))
        assert cancel.status_code == 404
    plane[3].assert_not_called()


@pytest.mark.parametrize("field", ["tenant_id", "actor_user_id", "application_id"])
def test_claim_and_completion_are_scoped_to_owner(plane, field):
    with TestClient(fg_api.app) as client:
        assert run(client).status_code == 200
        original_id = ids.direct_request_id_for(OWNER, "key-1")
        plane[0][field] = {"tenant_id": "43", "actor_user_id": "u2", "application_id": "app2"}[field]
        assert ids.direct_request_id_for(plane[0], "key-1") != original_id
        assert run(client, body=bound_body(plane[0])).status_code == 200
    assert plane[3].call_count == 2


def test_claim_rechecks_completion_after_initial_cache_miss(plane):
    original = fg_api.get_completed
    reads = 0

    def race(*args):
        nonlocal reads
        reads += 1
        if reads == 1:
            ids.save_completed(ids.owner_key(OWNER), "DIRECT_EXECUTION", "key-1", ids.request_digest(BODY), RESULT,
                               execution_id="exe-1", principal=OWNER,
                               resource={"type": "ASSET", "id": "metric-1", "actions": ["execution.invoke", "asset.context.read"]})
            return None
        return original(*args)

    with TestClient(fg_api.app) as client, patch("app.fg_api.get_completed", side_effect=race):
        response = run(client)
        assert response.status_code == 200 and response.json() == FORMAL_RESULT
        assert journal._load() == {}
    assert reads == 2
    plane[3].assert_not_called()


def test_same_key_concurrent_requests_dispatch_once(plane):
    entered, release = threading.Event(), threading.Event()

    def execute(env):
        entered.set()
        assert release.wait(5)
        return RESULT, 200

    plane[3].side_effect = execute
    with TestClient(fg_api.app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(run, client)
        try:
            assert entered.wait(5)
            assert run(client).status_code == 409
        finally:
            release.set()
        assert first.result(timeout=5).status_code == 200
        assert run(client).status_code == 200
    assert plane[3].call_count == 1


def test_concurrent_distinct_completions_preserve_all_records(plane):
    barrier = threading.Barrier(16)

    def complete(i):
        barrier.wait(timeout=5)
        operation = "DIRECT_EXECUTION" if i % 2 else "SERVICE_EXECUTION"
        ids.save_completed(ids.owner_key(OWNER), operation, f"parallel-{i}", "sha256:" + "a" * 64,
                           {"status": "SUCCESS", "index": i}, principal=OWNER)

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(complete, range(16)))
    for i in range(16):
        operation = "DIRECT_EXECUTION" if i % 2 else "SERVICE_EXECUTION"
        assert ids.record_for(ids.owner_key(OWNER), operation, f"parallel-{i}")["result"]["index"] == i
