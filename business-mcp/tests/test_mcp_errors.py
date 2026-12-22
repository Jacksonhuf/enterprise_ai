"""Verify the public error contract against a real local broker connection."""
import json
import os
import subprocess
import sys
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from business_mcp import mcp_broker, mcp_server
from business_mcp.mcp_http import create_app


SECRET = "private-upstream-diagnostic"
ARGS = {"service_id": "example", "version": "v1", "arguments": {}}
CALL = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "invoke_business_service", "arguments": ARGS}}
GRAPH_ARGS = {"asset_id": "a" * 32, "start": "urn:node", "predicate": "urn:related",
              "direction": "OUT", "depth": 3}


@pytest.fixture
def broker(monkeypatch):
    token = "a" * 43
    instance = mcp_broker.Broker({
        "de_url": "http://127.0.0.1:8034", "abc_url": "http://127.0.0.1:18082",
        "service_token": "operator-token", "client_token": token,
        "expires_at": int(time.time()) + 60, "release_id": "release", "turn_id": "turn",
        "delegations": {"application_turn": "delegation-token"},
        "tools": ["invoke_business_service", "describe_graph_queries", "query_graph_facts"],
    })
    with mcp_broker.serve(instance, 0) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        monkeypatch.setenv("COGNARA_MCP_BROKER_URL", url)
        monkeypatch.setenv("COGNARA_MCP_CLIENT_TOKEN", token)
        monkeypatch.delenv("COGNARA_MCP_CLIENT_TOKEN_FILE", raising=False)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield instance, url
        finally:
            server.shutdown()
            thread.join()


def assert_error(result, code, unknown, *, structured=True):
    assert result["isError"] is True
    data = json.loads(result["content"][0]["text"])
    if structured:
        assert result["structuredContent"] == data
    else:
        assert "structuredContent" not in result
    assert data["error"]["code"] == code
    assert data["error"]["retryable"] is False
    assert data["error"]["unknown_outcome"] is unknown
    diagnostics = data["diagnostics"]
    assert diagnostics == result["_meta"]["enterprise-business/diagnostics"]
    assert len(diagnostics["request_id"]) == 32
    assert diagnostics["server_version"] == mcp_server.SERVER_VERSION
    assert diagnostics["elapsed_ms"] >= 0
    assert SECRET not in json.dumps(result)
    return data["error"]


@pytest.mark.parametrize(("status", "body", "code", "unknown"), [
    (400, {"error": SECRET}, "INVALID_ARGUMENTS", False),
    (403, {"error": SECRET}, "SCOPE_DENIED", False),
    (404, {"error": SECRET}, "SCOPE_DENIED", False),
    (429, {"error": {"code": "GRAPH_LIMIT", "message": SECRET}}, "BAD_UPSTREAM_RESPONSE", True),
    (504, {"error": SECRET}, "TIMEOUT_UNKNOWN", True),
    (503, {"error": SECRET}, "BAD_UPSTREAM_RESPONSE", True),
    (200, [SECRET], "BAD_UPSTREAM_RESPONSE", True),
    (200, {"status": SECRET}, "BAD_UPSTREAM_RESPONSE", True),
    (200, {"status": "FAILED", "service_execution_id": "svc_1", "error": SECRET},
     "EXECUTION_FAILED", False),
])
def test_broker_errors_reach_http_and_text(broker, monkeypatch, status, body, code, unknown):
    monkeypatch.setattr(mcp_broker.httpx, "request", lambda *a, **kw: httpx.Response(status, json=body))
    token = "b" * 43
    client = TestClient(create_app(token))
    headers = {"Authorization": "Bearer " + token, "MCP-Protocol-Version": "2025-06-18"}
    response = client.post("/mcp", headers=headers, json=CALL)
    assert response.status_code == 200
    error = assert_error(response.json()["result"], code, unknown)
    if code == "SCOPE_DENIED":
        assert "does not indicate whether" in error["message"]
    if unknown:
        assert "Do not automatically retry" in error["message"]


@pytest.mark.parametrize(("tool", "arguments", "path", "status", "upstream_code", "code"), [
    ("query_graph_facts", GRAPH_ARGS, "graph-query", 429, "GRAPH_LIMIT", "GRAPH_LIMIT"),
    ("describe_graph_queries", {"asset_id": GRAPH_ARGS["asset_id"]}, "graph-capabilities",
     429, "GRAPH_LIMIT", "GRAPH_LIMIT"),
    ("query_graph_facts", GRAPH_ARGS, "graph-query", 429, "RATE_LIMIT", "BAD_UPSTREAM_RESPONSE"),
    ("query_graph_facts", GRAPH_ARGS, "graph-query", 429, None, "BAD_UPSTREAM_RESPONSE"),
    ("query_graph_facts", GRAPH_ARGS, "graph-query", 401, "GRAPH_LIMIT", "SCOPE_DENIED"),
    ("query_graph_facts", GRAPH_ARGS, "graph-query", 403, "GRAPH_LIMIT", "SCOPE_DENIED"),
])
def test_graph_limit_uses_only_c1_status_and_code(broker, monkeypatch, tool, arguments, path,
                                                   status, upstream_code, code):
    def upstream(method, url, *, json, **kwargs):
        assert method == "POST"
        assert httpx.URL(url).path == "/c1/v1/" + path
        assert json == arguments
        if upstream_code is None:
            return httpx.Response(status, text=SECRET)
        return httpx.Response(status, json={"error": {"code": upstream_code, "message": SECRET,
                                                       "max_depth": 2}, "nodes": [SECRET]})

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    call = {**CALL, "params": {"name": tool, "arguments": arguments}}
    for protocol in ("2024-11-05", "2025-06-18"):
        result = mcp_server.handle_message(call, protocol=protocol)["result"]
        error = assert_error(result, code, False, structured=protocol == "2025-06-18")
        assert error.keys() == {"code", "message", "retryable", "unknown_outcome"}
        assert "max_depth" not in json.dumps(result)
        if code == "GRAPH_LIMIT":
            assert "exceeds a graph limit" in error["message"]
        if code == "SCOPE_DENIED":
            assert "does not indicate whether" in error["message"]


def test_anonymous_broker_graph_request_never_reaches_c1(broker, monkeypatch):
    _, url = broker
    requests = []
    monkeypatch.setattr(mcp_broker.httpx, "request", lambda *a, **kw: requests.append(a))
    response = httpx.post(url + "/call", json={"name": "query_graph_facts", "arguments": GRAPH_ARGS},
                          trust_env=False)
    assert response.status_code == 401
    assert response.json() == mcp_server.BusinessToolError("SCOPE_DENIED").payload()
    assert requests == []


def test_expiry_reaches_stdio_and_requires_matching_token(broker):
    instance, url = broker
    instance.expires_at = int(time.time())
    denied = httpx.post(url + "/call", headers={"Authorization": "Bearer " + "q" * 43},
                        json={"name": "invoke_business_service", "arguments": ARGS}, trust_env=False)
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "SCOPE_DENIED"

    init = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"}}
    child = subprocess.run([sys.executable, "-B", "-m", "business_mcp.mcp_server"],
                           input="\n".join(map(json.dumps, (init, CALL))) + "\n",
                           capture_output=True, text=True, check=True, timeout=10, env=os.environ.copy())
    assert not child.stderr
    result = json.loads(child.stdout.splitlines()[1])["result"]
    assert_error(result, "GRANT_EXPIRED", False, structured=False)


def test_invalid_args_are_rejected_before_invocation():
    result = mcp_server.handle_message({**CALL, "params": {"name": "invoke_business_service",
                                                            "arguments": {"unexpected": SECRET}}},
                                       invoke=lambda *a: pytest.fail("invalid call reached upstream"))["result"]
    assert_error(result, "INVALID_ARGUMENTS", False)


def test_partial_service_result_does_not_forward_backend_diagnostics(broker, monkeypatch):
    body = {"status": "PARTIAL", "service_execution_id": "svc_1", "error": {"message": SECRET},
            "partial_reason": SECRET, "result": {"rows": []}}
    monkeypatch.setattr(mcp_broker.httpx, "request", lambda *a, **kw: httpx.Response(200, json=body))
    result = mcp_server.handle_message(CALL)["result"]
    assert result["isError"] is False
    data = result["structuredContent"]
    assert data["status"] == "PARTIAL"
    assert data["result"] == {"rows": []}
    assert data["error"]["code"] == "PARTIAL_RESULT"
    assert SECRET not in json.dumps(result)


def test_disconnected_broker_and_uncertain_connection_loss(broker, monkeypatch):
    def fail(error):
        def post(*a, **kw):
            raise error(SECRET)
        return post

    monkeypatch.setattr(mcp_server.httpx, "post", fail(httpx.ConnectError))
    result = mcp_server.handle_message(CALL)["result"]
    error = result["structuredContent"]["error"]
    assert error["code"] == "BROKER_UNAVAILABLE"
    assert error["retryable"] is True
    assert error["unknown_outcome"] is False
    assert SECRET not in json.dumps(result)
    monkeypatch.setattr(mcp_server.httpx, "post", fail(httpx.ReadError))
    assert_error(mcp_server.handle_message(CALL)["result"], "BAD_UPSTREAM_RESPONSE", True)
