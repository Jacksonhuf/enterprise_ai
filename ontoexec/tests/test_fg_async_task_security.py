"""HTTP regressions for async task ownership, current grants and replay binding."""
from __future__ import annotations

import copy
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config
from app import fg_idempotency
from app import fg_async_tasks as tasks
from app.fg_api import app

PRINCIPALS = {
    "owner": {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"},
    "user": {"tenant_id": "42", "actor_user_id": "u2", "application_id": "app1"},
    "application": {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app2"},
    "tenant": {"tenant_id": "43", "actor_user_id": "u1", "application_id": "app1"},
}
BODY = {"operation": "SERVICE_EXECUTION",
        "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
        "channel": "INTERNAL_APPLICATION",
        "arguments": {"order_id": "SO1002", "target_quantity": 350},
        "correlation_context": {
            "turn_id": "async-security-turn",
            "application_release_id": "async-security-release",
            "assistant_message_id": "async-security-message",
            "tool_call_id": "async-security-tool",
        }}


def headers(who="owner", purpose="application_turn", key="shared-key"):
    return {"Authorization": "Bearer test-token", "X-Delegation-Token": who,
            "X-Request-ID": "async-task-security-1",
            "X-Invocation-Purpose": purpose, "Idempotency-Key": key}


@pytest.fixture
def plane(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    # This module imports DATA_DIR by value, so changing config alone is insufficient.
    monkeypatch.setattr(fg_idempotency, "DATA_DIR", tmp_path)
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("DE_FG_URL", "http://fg-fixture.invalid")
    monkeypatch.setenv("DE_FG_ASYNC_TASKS", "1")
    denied = set()

    def callback(url, **kwargs):
        principal = PRINCIPALS[kwargs["headers"]["X-Delegation-Token"]]
        if url.endswith("identity/introspect"):
            body = {"active": True, "principal_context": principal}
        elif url.endswith("authorization/check"):
            body = {"decision": "DENY" if "service.invoke" in denied else "ALLOW"}
        else:
            raise AssertionError(url)
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    # Stub only the task module's worker constructor; TestClient needs real threads.
    worker = Mock()
    with patch("app.fg_api.httpx.post", side_effect=callback), patch.object(
        tasks, "threading", SimpleNamespace(Thread=worker)
    ):
        try:
            yield TestClient(app), denied, worker
        finally:
            # The patched constructor records a placeholder worker that cannot
            # execute its own cleanup. Remove it before another test inspects the
            # process-wide worker drain state.
            with tasks._workers_condition:
                tasks._workers.clear()
                tasks._workers_condition.notify_all()


def submit(plane, who="owner", body=None):
    return plane[0].post("/internal/v1/async-tasks", json=body or BODY, headers=headers(who))


def access(plane, task_id, operation, who="owner"):
    client = plane[0]
    if operation == "poll":
        return client.get(f"/internal/v1/async-tasks/{task_id}",
                          headers=headers(who, "execution_recovery"))
    if operation == "cancel":
        return client.post(f"/internal/v1/async-tasks/{task_id}/cancel", json={},
                           headers=headers(who, "execution_cancel"))
    if operation == "replay":
        return submit(plane, who)
    return client.post("/internal/v1/execution-requests/lookup", json={
        "operation": "SERVICE_EXECUTION", "idempotency_key": "shared-key",
        "request_digest": "sha256:" + "0" * 64, "async_task_id": task_id,
    }, headers=headers(who, "execution_recovery"))


@pytest.mark.parametrize("who", ["user", "application", "tenant"])
def test_same_key_is_isolated_by_trusted_owner(plane, who):
    first = submit(plane).json()["task_id"]
    other = submit(plane, who).json()["task_id"]
    assert other != first
    assert len(tasks._load()) == 2
    assert tasks.get_task(first)["service_execution_id"] != tasks.get_task(other)["service_execution_id"]


def test_same_owner_replay_binds_request_body(plane):
    first = submit(plane)
    assert first.status_code == 200
    assert submit(plane).json() == first.json()
    changed = copy.deepcopy(BODY)
    changed["arguments"]["target_quantity"] = 351
    conflict = submit(plane, body=changed)
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert plane[2].call_count == 1


@pytest.mark.parametrize("who", ["user", "application", "tenant"])
@pytest.mark.parametrize("operation", ["poll", "cancel", "lookup"])
def test_other_owner_cannot_read_cancel_or_recover(plane, who, operation):
    task_id = submit(plane).json()["task_id"]
    tasks._patch_task(task_id, state="SUCCEEDED", result={"summary": "private-result"})
    before = tasks._load()
    response = access(plane, task_id, operation, who)
    assert response.status_code == 404, response.text
    assert "private-result" not in response.text
    assert tasks._load() == before


@pytest.mark.parametrize("operation", ["poll", "cancel", "lookup", "replay"])
def test_current_service_revocation_blocks_access(plane, operation):
    task_id = submit(plane).json()["task_id"]
    tasks._patch_task(task_id, state="SUCCEEDED", result={"summary": "private-result"})
    before = tasks._load()
    plane[1].add("service.invoke")
    response = access(plane, task_id, operation)
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "AUTHORIZATION_DENIED"
    assert "private-result" not in response.text
    assert tasks._load() == before


def test_owner_can_poll_cancel_and_recover(plane):
    task_id = submit(plane).json()["task_id"]
    assert access(plane, task_id, "poll").json()["state"] == "PENDING"
    assert access(plane, task_id, "lookup").json()["state"] == "IN_PROGRESS"
    assert access(plane, task_id, "cancel").json()["status"] == "CANCELED"


def test_legacy_unbound_task_is_not_adopted_by_caller(plane):
    import hashlib
    task_id = "atask_" + hashlib.sha256(b"shared-key").hexdigest()[:24]
    tasks._save({task_id: {"task_id": task_id, "state": "SUCCEEDED",
                          "idempotency_key": "shared-key", "result": {"summary": "private-result"}}})
    for operation in ["poll", "cancel", "lookup"]:
        response = access(plane, task_id, operation)
        assert response.status_code == 404, response.text
        assert "private-result" not in response.text
    assert submit(plane).status_code == 409


def test_task_hint_does_not_expose_an_unrelated_cached_result(plane):
    from app.fg_idempotency import owner_key, save_completed
    task_id = submit(plane).json()["task_id"]
    tasks._patch_task(task_id, state="SUCCEEDED", result={"summary": "authorized-task"})
    save_completed(owner_key(PRINCIPALS["owner"]), "SERVICE_EXECUTION", "shared-key",
                   "sha256:" + "0" * 64, {"summary": "unrelated-cache"})
    response = access(plane, task_id, "lookup")
    assert response.status_code == 200, response.text
    assert response.json()["service_result"]["summary"] == "authorized-task"
    assert "unrelated-cache" not in response.text


def test_service_execution_ids_use_the_full_idempotency_key():
    from app.fg_idempotency import service_execution_id_for
    prefix = "x" * 24
    assert service_execution_id_for(PRINCIPALS["owner"], prefix + "a") != service_execution_id_for(
        PRINCIPALS["owner"], prefix + "b"
    )
