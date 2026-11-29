"""R14: synchronous leftovers are unknown; restart and cancellation never replay them."""
from pathlib import Path
import os
import signal
import subprocess
import sys
import threading
import time
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api, fg_cancel, fg_idempotency as ids, fg_in_flight as journal
from app.errors import DeError
from app.fg_sync_runtime import service_runtime, acquire_service_lease

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"}
RESOURCE = {"type": "SERVICE", "id": "svc-1", "actions": ["service.invoke"]}
BODY = {
    "service_ref": {"service_id": "svc-1", "version": "1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {},
    "correlation_context": {
        "turn_id": "turn1",
        "application_release_id": "release1",
        "assistant_message_id": "assistant1",
        "tool_call_id": "tool1",
    },
}
TARGET = ids.service_execution_id_for(OWNER, "key-1")


@pytest.fixture
def plane(tmp_path, monkeypatch):
    for module in (config, ids, fg_api):
        monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_ASYNC_TASKS", "0")
    monkeypatch.setenv("DE_FG_ASYNC_ABORT", "1")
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
            patch("app.fg_service_invoke.e.detail", return_value={}), \
            patch("app.fg_service_invoke.e.catalog", return_value=[{
                "service_id": "svc-1", "version": "1", "status": "PUBLISHED"}]), \
            patch("app.fg_service_invoke.e.invoke", return_value={"status": "SUCCESS", "data": {}}) as invoke:
        yield tmp_path, principal, denied, invoke


def headers(purpose="execution_recovery"):
    return {"Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
            "X-Request-ID": "sync-restart-1",
            "X-Invocation-Purpose": purpose, "Idempotency-Key": "key-1"}


def seed(state="RUNNING"):
    journal._save({TARGET: {"kind": "SERVICE_EXECUTION", "operation": "SERVICE_EXECUTION",
                           "owner": dict(OWNER), "resource": dict(RESOURCE), "state": state}})


def cancel(client):
    return client.post(f"/internal/v1/service-executions/{TARGET}/cancel", json={"reason": "user_stop"}, headers=headers("execution_cancel"))


def test_sigkill_leaves_receipt_and_restart_blocks_cancel_and_replay(plane):
    code = '''
import signal
from app.fg_sync_runtime import service_runtime
from app.fg_in_flight import service_execution_in_flight
from app.fg_idempotency import service_execution_id_for
p = {"tenant_id":"42", "actor_user_id":"u1", "application_id":"app1"}
with service_runtime():
    with service_execution_in_flight(service_execution_id_for(p,"key-1"), principal=p,
            resource={"type":"SERVICE","id":"svc-1","actions":["service.invoke"]}):
        signal.pause()
'''
    env = {**os.environ, "DE_DATA_DIR": str(plane[0]),
           "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    process = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 10
        while not journal._path().exists() and time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail(process.stderr.read().decode())
            time.sleep(.02)
        assert journal.record_by_id(TARGET)["state"] == "RUNNING"
        process.send_signal(signal.SIGKILL)
        assert process.wait(timeout=10) == -signal.SIGKILL
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        process.stdout.close()
        process.stderr.close()
    with TestClient(fg_api.app) as client:
        assert journal.record_by_id(TARGET)["state"] == "INTERRUPTED"
        assert not journal.is_in_flight(TARGET)
        response = cancel(client)
        assert response.status_code == 409, response.text
        assert response.json()["error"]["retryable"] is False
        assert set(response.json()["error"]) == {"code", "message", "retryable"}
        lookup = client.post("/internal/v1/execution-requests/lookup", json={
            "operation": "SERVICE_EXECUTION", "idempotency_key": "key-1",
            "request_digest": ids.request_digest(BODY)}, headers=headers())
        assert lookup.json()["state"] == "UNKNOWN"
        assert lookup.json()["safe_to_resubmit_same_key"] is False
        replay = client.post("/internal/v1/service-executions", json=BODY, headers=headers("application_turn"))
        assert replay.status_code == 409, replay.text
    plane[3].assert_not_called()
    assert not (plane[0] / "fg_abort_signals.json").exists()
    assert not (plane[0] / "fg_cancel_intents.json").exists()


@pytest.mark.parametrize("state", ["RUNNING", "UNCERTAIN", "INTERRUPTED", None])
def test_leftover_authorization_precedes_unknown_cancel_and_cached_replay(plane, state):
    seed(state)
    fg_cancel.record(fg_cancel.cancel_replay_key(OWNER, "SERVICE_EXECUTION", "key-1"), {
        "target_id": TARGET, "status": "CANCEL_ACCEPTED"})
    with TestClient(fg_api.app) as client:
        plane[1]["actor_user_id"] = "other"
        assert cancel(client).status_code == 404
        plane[1].update(OWNER)
        plane[2].add("service.invoke")
        assert cancel(client).status_code == 403
        plane[2].clear()
        assert cancel(client).status_code == 409
    plane[3].assert_not_called()
    assert not (plane[0] / "fg_abort_signals.json").exists()


def test_completed_cache_still_returns_original_result_after_restart(plane):
    seed()
    result = {
        "service_execution_id": TARGET,
        "status": "SUCCESS",
        "service_ref": dict(BODY["service_ref"]),
        "dependency_snapshot_ref": "snapshot-restart-v1",
        "result": {"summary": "original"},
        "step_executions": [],
        "error": None,
    }
    ids.save_completed(ids.owner_key(OWNER), "SERVICE_EXECUTION", "key-1", ids.request_digest(BODY), result,
                       service_execution_id=TARGET,
                       service_ref=dict(BODY["service_ref"]),
                       dependency_snapshot_ref="snapshot-restart-v1",
                       principal=OWNER, resource=RESOURCE)
    with TestClient(fg_api.app) as client:
        response = client.post("/internal/v1/service-executions", json=BODY, headers=headers("application_turn"))
        assert response.status_code == 200 and response.json() == result
        assert cancel(client).json()["status"] == "ALREADY_TERMINAL"
        plane[2].add("service.invoke")
        assert client.post("/internal/v1/service-executions", json=BODY, headers=headers("application_turn")).status_code == 403
        assert cancel(client).status_code == 403
    plane[3].assert_not_called()


def test_completion_between_initial_cache_read_and_claim_does_not_execute_again(plane):
    from app.fg_service_invoke import get_completed
    result = {
        "service_execution_id": TARGET,
        "status": "SUCCESS",
        "service_ref": dict(BODY["service_ref"]),
        "dependency_snapshot_ref": "snapshot-restart-v1",
        "result": {"summary": "already completed"},
        "step_executions": [],
        "error": None,
    }
    calls = 0

    def racing_cache(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            ids.save_completed(ids.owner_key(OWNER), "SERVICE_EXECUTION", "key-1", ids.request_digest(BODY), result,
                               service_execution_id=TARGET,
                               service_ref=dict(BODY["service_ref"]),
                               dependency_snapshot_ref="snapshot-restart-v1",
                               principal=OWNER, resource=RESOURCE)
            return None
        return get_completed(*args)

    with TestClient(fg_api.app) as client, patch("app.fg_service_invoke.get_completed", side_effect=racing_cache):
        response = client.post("/internal/v1/service-executions", json=BODY, headers=headers("application_turn"))
        assert response.status_code == 200 and response.json() == result
    assert calls == 2
    assert journal._load() == {}
    plane[3].assert_not_called()


def test_accepted_async_worker_keeps_service_runtime_lease_after_shutdown(plane, monkeypatch):
    from app import fg_async_tasks as tasks
    monkeypatch.setenv("DE_FG_ASYNC_TASKS", "1")
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    original_worker = tasks._run_service_task_leased

    def waiting_worker(*args):
        try:
            original_worker(*args)
        finally:
            finished.set()

    def paused(*args):
        entered.set()
        assert release.wait(5)

    try:
        with patch("app.fg_async_tasks._run_service_task", side_effect=paused), \
                patch("app.fg_async_tasks._run_service_task_leased", side_effect=waiting_worker), \
                patch("app.fg_async_tasks.wait_for_async_tasks", return_value=False):
            with TestClient(fg_api.app) as client:
                response = client.post("/internal/v1/async-tasks", json=dict(BODY, operation="SERVICE_EXECUTION"), headers=headers("application_turn"))
                assert response.status_code in (200, 202), response.text
                assert entered.wait(5)
            # Changing async feature flags cannot bypass an already accepted worker's service lease.
            monkeypatch.setenv("DE_FG_ASYNC_TASKS", "0")
            with pytest.raises(RuntimeError, match="single|独占"):
                with TestClient(fg_api.app):
                    pass
            release.set()
            assert finished.wait(5)
    finally:
        release.set()
    with TestClient(fg_api.app):
        pass


def test_second_runtime_cannot_reconcile_live_or_draining_request(plane):
    with service_runtime():
        seed()
        lease = acquire_service_lease()
        with pytest.raises(RuntimeError, match="single|独占"):
            with service_runtime():
                pass
        assert journal.record_by_id(TARGET)["state"] == "RUNNING"
    try:
        with pytest.raises(RuntimeError, match="single|独占"):
            with service_runtime():
                pass
        assert journal.record_by_id(TARGET)["state"] == "RUNNING"
    finally:
        os.close(lease)
    with service_runtime():
        assert journal.record_by_id(TARGET)["state"] == "INTERRUPTED"


def test_concurrent_claim_has_one_dispatch_and_preserves_other_records(plane):
    barrier = threading.Barrier(2)
    outcomes = []

    def claim():
        barrier.wait(timeout=5)
        try:
            with journal.service_execution_in_flight(TARGET, principal=OWNER, resource=RESOURCE):
                outcomes.append("accepted")
                entered.set()
                release.wait(timeout=5)
        except DeError:
            outcomes.append("rejected")
            rejected.set()

    entered, release, rejected = threading.Event(), threading.Event(), threading.Event()
    workers = [threading.Thread(target=claim) for _ in range(2)]
    for worker in workers: worker.start()
    try:
        assert entered.wait(5) and rejected.wait(5)
        with journal.service_execution_in_flight("other", principal=OWNER, resource=RESOURCE):
            assert journal.record_by_id(TARGET)["state"] == "RUNNING"
            assert journal.record_by_id("other")["state"] == "RUNNING"
    finally:
        release.set()
        for worker in workers: worker.join(timeout=5)
    assert sorted(outcomes) == ["accepted", "rejected"]
    assert journal._load() == {}


def test_failure_keeps_uncertainty_and_blocks_redispatch(plane):
    with pytest.raises(OSError):
        with journal.service_execution_in_flight(TARGET, principal=OWNER, resource=RESOURCE):
            raise OSError("lost result")
    assert journal.record_by_id(TARGET)["state"] == "UNCERTAIN"
    with pytest.raises(DeError):
        with journal.service_execution_in_flight(TARGET, principal=OWNER, resource=RESOURCE):
            pytest.fail("replayed uncertain work")


def test_failed_atomic_write_keeps_previous_journal(plane):
    seed()
    before = journal._path().read_bytes()
    with patch("app.fg_in_flight.os.replace", side_effect=OSError("disk failure")):
        with pytest.raises(OSError):
            journal._save({})
    assert journal._path().read_bytes() == before
    assert not list(plane[0].glob("fg_in_flight-*.tmp"))


@pytest.mark.parametrize("damaged", [b'{"broken":', b'[]', b'{"bad":null}'])
def test_damaged_journal_blocks_startup_and_preserves_bytes(plane, damaged):
    journal._path().write_bytes(damaged)
    with pytest.raises(ValueError):
        with service_runtime():
            pytest.fail("started without trusted journal")
    assert journal._path().read_bytes() == damaged
