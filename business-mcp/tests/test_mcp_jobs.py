"""Offline job admission, execution, scope, and loopback regressions."""

import threading
import time

import httpx
import pytest

from business_mcp import mcp_broker, mcp_jobs, mcp_server


SUBMIT = "submit_service_execution"
STATUS = "get_service_execution_status"
INVOKE = "invoke_business_service"
REF = {"service_id": "example", "version": "v1"}
ARGS = {**REF, "arguments": {"order": "sample", "target": 42}}
SERVICE_RESPONSE = {"status": "SUCCESS", "service_execution_id": "svc_1",
                    "step_executions": [{"execution_id": "exe_1"}], "result": {"rows": [1]}}


def make_broker(tools=(SUBMIT, STATUS), **overrides):
    return mcp_broker.Broker({
        "de_url": "http://127.0.0.1:8034", "abc_url": "http://127.0.0.1:18082",
        "client_token": "x" * 43, "service_token": "service", "delegations": {"application_turn": "turn-token"},
        "release_id": "release", "turn_id": "turn", "expires_at": int(time.time()) + 60,
        "tools": tools, "service_refs": [REF], **overrides,
    })


def submit(broker, key="request-1", args=ARGS):
    return broker.call(SUBMIT, {**args, "request_key": key})


def poll(broker, job):
    return broker.call(STATUS, {"execution_handle": job["execution_handle"]})


def terminal(broker, job):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        snapshot = poll(broker, job)
        if snapshot["status"] not in {"QUEUED", "RUNNING"}:
            return snapshot
        time.sleep(0.01)
    pytest.fail("Local job did not finish")


def test_dedup_single_worker_bounded_admission_and_evidence(monkeypatch):
    broker = make_broker()
    monkeypatch.setattr(mcp_jobs, "MAX_ACTIVE_JOBS", 2)
    monkeypatch.setattr(mcp_jobs, "MAX_GRANT_JOBS", 3)
    started, release = threading.Event(), threading.Event()
    calls = []

    def upstream(method, url, *, json, headers, **options):
        calls.append(json)
        assert url.endswith("/internal/v1/service-executions") and method == "POST"
        assert headers["X-Invocation-Purpose"] == "application_turn"
        assert headers["X-Delegation-Token"] == "turn-token"
        assert headers["Idempotency-Key"] == json["correlation_context"]["tool_call_id"]
        assert json["service_ref"] == REF and json["arguments"] == ARGS["arguments"]
        assert options["trust_env"] is options["follow_redirects"] is False
        started.set()
        assert release.wait(5)
        return httpx.Response(200, json=SERVICE_RESPONSE)

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    first = submit(broker)
    try:
        assert len(first["execution_handle"]) == 43 and first["status"] == "QUEUED"
        assert started.wait(3)
        same = submit(broker, args={**ARGS, "arguments": {"target": 42, "order": "sample"}})
        assert same == {**first, "status": "RUNNING"}
        with pytest.raises(mcp_server.BusinessToolError, match="different execution") as conflict:
            submit(broker, args={**ARGS, "arguments": {"target": 43}})
        assert conflict.value.code == "REQUEST_KEY_CONFLICT"
        second = submit(broker, "request-2")
        assert second["execution_handle"] != first["execution_handle"]
        assert poll(broker, second)["status"] == "QUEUED"
        for _ in range(4):
            assert poll(broker, first)["status"] == "RUNNING"
        with pytest.raises(mcp_server.BusinessToolError) as limit:
            submit(broker, "request-3")
        assert limit.value.code == "JOB_LIMIT" and not limit.value.unknown_outcome
        assert len(calls) == 1
    finally:
        release.set()

    for job in (first, second):
        status = terminal(broker, job)
        assert status["status"] == "SUCCEEDED"
        assert status["execution"]["service_execution_id"] == "svc_1"
        assert status["execution"]["execution_ids"] == ["exe_1"]
        status["execution"]["execution_ids"].clear()
        assert poll(broker, job)["execution"]["execution_ids"] == ["exe_1"]
    assert len(calls) == 2
    assert submit(broker) == {**first, "status": "SUCCEEDED"}
    terminal(broker, submit(broker, "request-3"))
    with pytest.raises(mcp_server.BusinessToolError) as full:
        submit(broker, "request-4")
    assert full.value.code == "JOB_LIMIT"
    assert submit(broker)["execution_handle"] == first["execution_handle"]
    assert len(calls) == 3


def test_async_scope_expiry_and_restart_do_not_dispatch(monkeypatch):
    def untouched(*_args, **_kwargs):
        pytest.fail("Unexpected upstream dispatch")

    monkeypatch.setattr(mcp_broker.httpx, "request", untouched)
    with pytest.raises(mcp_server.BusinessToolError) as denied:
        submit(make_broker(tools=(INVOKE,)))
    assert denied.value.code == "SCOPE_DENIED"
    broker = make_broker()
    for name, args, code in (
        (INVOKE, ARGS, "SCOPE_DENIED"),
        (SUBMIT, ARGS, "INVALID_ARGUMENTS"),
        (SUBMIT, {**ARGS, "request_key": "x\n"}, "INVALID_ARGUMENTS"),
        (SUBMIT, {**ARGS, "service_id": "out-of-scope", "request_key": "request-1"}, "SCOPE_DENIED"),
    ):
        with pytest.raises(mcp_server.BusinessToolError) as invalid:
            broker.call(name, args)
        assert invalid.value.code == code

    with pytest.raises(mcp_server.BusinessToolError) as fresh:
        poll(make_broker(), {"execution_handle": "A" * 43})
    assert fresh.value.code == "JOB_UNKNOWN" and fresh.value.unknown_outcome and not fresh.value.retryable
    broker.expires_at = int(time.time())
    with pytest.raises(mcp_server.BusinessToolError) as expired:
        submit(broker)
    assert expired.value.code == "GRANT_EXPIRED"
    with pytest.raises(mcp_server.BusinessToolError) as expired_poll:
        poll(broker, {"execution_handle": "A" * 43})
    assert expired_poll.value.code == "GRANT_EXPIRED" and expired_poll.value.unknown_outcome


def test_fresh_process_cannot_recover_an_actual_prior_handle(monkeypatch):
    original = make_broker()
    monkeypatch.setattr(mcp_broker.httpx, "request", lambda *_a, **_kw: httpx.Response(200, json=SERVICE_RESPONSE))
    job = submit(original)
    assert terminal(original, job)["status"] == "SUCCEEDED"
    with pytest.raises(mcp_server.BusinessToolError) as missing:
        poll(make_broker(), job)
    assert missing.value.code == "JOB_UNKNOWN" and missing.value.unknown_outcome


def test_worker_rechecks_expiry_before_dequeue_dispatch(monkeypatch):
    broker = make_broker()
    started, release, queued_checked = threading.Event(), threading.Event(), threading.Event()
    original = broker._jobs._invoke
    calls = []

    def run(args):
        if args["arguments"].get("second"):
            try:
                return original(args)
            finally:
                queued_checked.set()
        return original(args)

    def upstream(*_args, **_kwargs):
        calls.append(1)
        started.set()
        assert release.wait(5)
        return httpx.Response(200, json=SERVICE_RESPONSE)

    monkeypatch.setattr(broker._jobs, "_invoke", run)
    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    submit(broker)
    try:
        assert started.wait(3)
        submit(broker, "request-2", {**ARGS, "arguments": {"second": True}})
        broker.expires_at = int(time.time())
    finally:
        release.set()
    assert queued_checked.wait(3)
    assert calls == [1]


@pytest.mark.parametrize("outcome,code,status", [("timeout", "TIMEOUT_UNKNOWN", "UNKNOWN"),
    ("business-failure", "EXECUTION_FAILED", "FAILED"), ("bad-response", "BAD_UPSTREAM_RESPONSE", "UNKNOWN")])
def test_terminal_errors_use_public_catalog(monkeypatch, outcome, code, status):
    broker = make_broker()
    secret = "upstream-private-diagnostic"

    def upstream(*_args, **_kwargs):
        if outcome == "timeout":
            raise httpx.ReadTimeout(secret)
        if outcome == "bad-response":
            return httpx.Response(200, text=secret)
        return httpx.Response(200, json={**SERVICE_RESPONSE, "status": "FAILED", "error": secret})

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    snapshot = terminal(broker, submit(broker))
    assert snapshot["status"] == status
    assert snapshot["error"]["code"] == code
    assert snapshot["error"]["unknown_outcome"] is (status == "UNKNOWN")
    assert not snapshot["error"]["retryable"]
    assert secret not in mcp_server.json_text(snapshot)


def test_loopback_poll_completes_while_sync_invocation_is_blocked(monkeypatch):
    broker = make_broker(tools=(SUBMIT, STATUS, INVOKE))
    started, release = threading.Event(), threading.Event()

    def upstream(*_args, **kwargs):
        if not kwargs["json"]["arguments"]:
            started.set()
            assert release.wait(8)
        return httpx.Response(200, json=SERVICE_RESPONSE)

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    with mcp_broker.serve(broker, 0) as server:
        monkeypatch.setenv("COGNARA_MCP_BROKER_URL", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setenv("COGNARA_MCP_CLIENT_TOKEN", broker.client_token)
        monkeypatch.delenv("COGNARA_MCP_CLIENT_TOKEN_FILE", raising=False)
        monkeypatch.setattr(mcp_server, "CLIENT_TIMEOUT", 3)
        monkeypatch.setattr(mcp_server, "ASYNC_CLIENT_TIMEOUT", 3)
        listener = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        sync_result = []
        sync = threading.Thread(target=lambda: sync_result.append(mcp_server.call_tool(INVOKE, {**REF, "arguments": {}})))
        listener.start()
        sync.start()
        try:
            assert started.wait(3)
            job = mcp_server.call_tool(SUBMIT, {**ARGS, "request_key": "http-1"})
            check = {"execution_handle": job["execution_handle"]}
            assert mcp_server.call_tool(STATUS, check)["status"] in {"QUEUED", "RUNNING", "SUCCEEDED"}
            with pytest.raises(mcp_server.BusinessToolError) as missing:
                mcp_server.call_tool(STATUS, {"execution_handle": "A" * 43})
            assert missing.value.code == "JOB_UNKNOWN" and missing.value.unknown_outcome
            assert not sync_result
        finally:
            release.set()
            sync.join(5)
            server.shutdown()
            listener.join(5)
        assert sync_result[0]["service_execution_id"] == "svc_1"
