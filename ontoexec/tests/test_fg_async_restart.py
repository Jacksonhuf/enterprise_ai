"""R14: interrupted async work is reconciled without rerunning business calls."""
from pathlib import Path
import os
import subprocess
import sys
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api, fg_async_tasks as tasks, fg_idempotency as ids

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"}
BODY = {
    "operation": "SERVICE_EXECUTION",
    "service_ref": {"service_id": "svc-1", "version": "1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {},
    "correlation_context": {
        "turn_id": "async-restart-turn",
        "application_release_id": "async-restart-release",
        "assistant_message_id": "async-restart-message",
        "tool_call_id": "async-restart-tool",
    },
}
DIGEST = ids.request_digest(BODY)
TASK = tasks.task_id_for_idempotency("key-1", OWNER)


def seed(state="RUNNING", **fields):
    row = {"task_id": TASK, "operation": "SERVICE_EXECUTION", "state": state,
           "owner": dict(OWNER), "service_ref": dict(BODY["service_ref"]),
           "idempotency_key": "key-1", "request_digest": DIGEST,
           "service_execution_id": ids.service_execution_id_for(OWNER, "key-1"),
           "result": None, "error": None, "created_at": "old", "updated_at": "old"}
    row.update(fields)
    tasks._save({TASK: row})
    return row


def cache(**fields):
    row = {"operation": "SERVICE_EXECUTION", "owner": dict(OWNER), "digest": DIGEST,
           "resource": {"type": "SERVICE", "id": "svc-1", "actions": ["service.invoke"]},
           "service_execution_id": ids.service_execution_id_for(OWNER, "key-1"),
           "result": {"status": "SUCCESS", "result": {"private": "value"}}}
    row.update(fields)
    ids._save({ids._record_key(ids.owner_key(OWNER), "SERVICE_EXECUTION", "key-1"): row})


@pytest.fixture
def plane(tmp_path, monkeypatch):
    for module in (config, ids, fg_api):
        monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_ASYNC_TASKS", "1")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("DE_FG_URL", "http://fg-fixture.invalid")
    principal, denied = dict(OWNER), set()

    def callback(url, **kwargs):
        if url.endswith("identity/introspect"):
            data = {"active": True, "principal_context": principal}
        elif url.endswith("authorization/check"):
            data = {"decision": "DENY" if kwargs["json"]["action"] in denied else "ALLOW"}
        else:
            raise AssertionError(url)
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    with patch("app.fg_api.store.init"), patch("app.fg_api.ensure_data_plane"), \
            patch("app.fg_api.httpx.post", side_effect=callback), \
            patch("app.fg_async_tasks.execute_service_execution") as execute:
        yield tmp_path, principal, denied, execute


def headers(purpose="execution_recovery"):
    return {"Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
            "X-Request-ID": "async-restart-1",
            "X-Invocation-Purpose": purpose, "Idempotency-Key": "key-1"}


@pytest.mark.parametrize("state", ["PENDING", "RUNNING"])
def test_startup_marks_interrupted_work_without_replay(plane, state):
    seed(state)
    with TestClient(fg_api.app) as client:
        poll = client.get(f"/internal/v1/async-tasks/{TASK}", headers=headers())
        assert poll.status_code == 200, poll.text
        assert poll.json()["state"] == "FAILED"
        assert poll.json()["error"]["retryable"] is False
        assert poll.json()["error"]["detail"]["recovery_required"] is True
        replay = client.post("/internal/v1/async-tasks", json=BODY, headers=headers("application_turn"))
        assert replay.status_code == 200
        assert replay.json()["state"] == "FAILED"
        lookup = client.post("/internal/v1/execution-requests/lookup", json={
            "operation": "SERVICE_EXECUTION", "idempotency_key": "key-1", "request_digest": DIGEST,
            "async_task_id": TASK}, headers=headers())
        assert lookup.json()["state"] == "FAILED"
        assert lookup.json()["safe_to_resubmit_same_key"] is False
    plane[3].assert_not_called()


def test_startup_recovers_already_persisted_result(plane):
    seed()
    cache()
    with TestClient(fg_api.app) as client:
        poll = client.get(f"/internal/v1/async-tasks/{TASK}", headers=headers())
        assert poll.status_code == 200
        assert poll.json()["state"] == "SUCCEEDED"
        assert poll.json()["result"]["result"]["private"] == "value"
        plane[2].add("service.invoke")
        assert client.get(f"/internal/v1/async-tasks/{TASK}", headers=headers()).status_code == 403
        plane[2].clear()
        plane[1]["actor_user_id"] = "other"
        assert client.get(f"/internal/v1/async-tasks/{TASK}", headers=headers()).status_code == 404
    plane[3].assert_not_called()


@pytest.mark.parametrize("fields", [
    {"digest": "sha256:" + "b" * 64}, {"owner": None},
    {"owner": dict(OWNER, application_id="other")}, {"resource": None},
    {"resource": {"type": "SERVICE", "id": "other", "actions": ["service.invoke"]}},
    {"service_execution_id": "other-execution"}, {"result": None},
])
def test_mismatched_completion_cannot_recover_private_result(plane, fields):
    seed()
    cache(**fields)
    with TestClient(fg_api.app):
        row = tasks.get_task(TASK)
        assert row["state"] == "FAILED"
        assert row["result"] is None
    plane[3].assert_not_called()


@pytest.mark.parametrize("state", ["SUCCEEDED", "FAILED", "CANCELED"])
def test_terminal_record_is_preserved_across_restarts(plane, state):
    seed(state)
    before = tasks._path().read_bytes()
    with TestClient(fg_api.app):
        assert tasks._path().read_bytes() == before
    with TestClient(fg_api.app):
        assert tasks._path().read_bytes() == before


def test_second_live_runtime_cannot_reconcile_first_workers(plane):
    with TestClient(fg_api.app):
        seed()
        with pytest.raises(RuntimeError, match="single|独占"):
            with TestClient(fg_api.app):
                pass
        assert tasks.get_task(TASK)["state"] == "RUNNING"
    # Lock released after shutdown; the next runtime can reconcile leftovers.
    with TestClient(fg_api.app):
        assert tasks.get_task(TASK)["state"] == "FAILED"


def test_canceled_pending_task_is_not_executed_by_late_worker(plane):
    seed("CANCELED")
    tasks._run_service_task(TASK, None, "key-1", BODY)
    plane[3].assert_not_called()
    assert tasks.get_task(TASK)["state"] == "CANCELED"


def test_abrupt_process_exit_is_detected_after_restart(plane):
    seed("PENDING")
    code = '''
import os
from app import fg_async_tasks as tasks

def abrupt(*args):
    os._exit(23)

tasks.execute_service_execution = abrupt
tasks._run_service_task(os.environ["TEST_TASK_ID"], None, "key-1", {})
'''
    repo = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "DE_DATA_DIR": str(plane[0]), "TEST_TASK_ID": TASK,
           "PYTHONPATH": os.pathsep.join(
               filter(None, (repo, os.environ.get("PYTHONPATH")))
           )}
    process = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, timeout=15)
    assert process.returncode == 23, process.stderr.decode()
    assert tasks.get_task(TASK)["state"] == "RUNNING"
    with TestClient(fg_api.app):
        assert tasks.get_task(TASK)["state"] == "FAILED"
    plane[3].assert_not_called()


def test_worker_lease_prevents_recovery_until_worker_exit(plane):
    from app.fg_async_recovery import acquire_worker_lease

    with TestClient(fg_api.app):
        seed()
        lease = acquire_worker_lease()
    try:
        with pytest.raises(RuntimeError, match="single|独占"):
            with TestClient(fg_api.app):
                pass
        assert tasks.get_task(TASK)["state"] == "RUNNING"
    finally:
        os.close(lease)
    with TestClient(fg_api.app):
        assert tasks.get_task(TASK)["state"] == "FAILED"


def test_failed_atomic_replace_preserves_previous_document(plane):
    seed()
    before = tasks._path().read_bytes()
    with patch("app.fg_async_tasks.os.replace", side_effect=OSError("disk failure")):
        with pytest.raises(OSError, match="disk failure"):
            seed("SUCCEEDED")
    assert tasks._path().read_bytes() == before
    assert not list(plane[0].glob("fg_async_tasks-*.tmp"))


def test_missing_digests_do_not_prove_completion(plane):
    seed(request_digest=None)
    cache(digest=None)
    with TestClient(fg_api.app):
        assert tasks.get_task(TASK)["state"] == "FAILED"
        assert tasks.get_task(TASK)["result"] is None


@pytest.mark.parametrize("damaged", [b'{"unfinished":', b'\xff', b'[]'])
def test_unreadable_completion_cache_does_not_block_startup(plane, damaged):
    seed()
    ids._path().write_bytes(damaged)
    with TestClient(fg_api.app):
        row = tasks.get_task(TASK)
        assert row["state"] == "FAILED"
        assert row["error"]["detail"]["recovery_required"] is True
        assert row["result"] is None
    assert ids._path().read_bytes() == damaged
    plane[3].assert_not_called()


def test_completion_atomic_write_failure_preserves_old_cache(plane):
    cache()
    before = ids._path().read_bytes()
    with patch("os.replace", side_effect=OSError("completion disk failure")):
        with pytest.raises(OSError, match="completion disk failure"):
            ids._save({"replacement": {}})
    assert ids._path().read_bytes() == before
    assert not list(plane[0].glob("fg_idempotency-*.tmp"))
