import io
import json
import pytest

from app import mcp_server


def test_mcp_initialize_and_tools_list():
    initialized = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert initialized["result"]["protocolVersion"] == mcp_server.PROTOCOL
    assert initialized["result"]["serverInfo"]["name"] == mcp_server.SERVER_NAME
    listed = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [tool["name"] for tool in listed["result"]["tools"]]
    assert names == ["list_business_capabilities", "invoke_business_service", "get_execution_trace"]


def test_mcp_stdio_rejects_ambiguous_json_and_continues(monkeypatch):
    incoming = io.StringIO(
        '[]\n{"id":1,"method":"tools/list","method":"initialize"}\n'
        '{"id":2,"method":"initialize"}\n'
    )
    outgoing = io.StringIO()
    monkeypatch.setattr(mcp_server.sys, "stdin", incoming)
    monkeypatch.setattr(mcp_server.sys, "stdout", outgoing)
    mcp_server.main()
    non_object, duplicate, valid = map(json.loads, outgoing.getvalue().splitlines())
    assert non_object["error"]["code"] == duplicate["error"]["code"] == -32700
    assert valid["id"] == 2 and valid["result"]["protocolVersion"] == mcp_server.PROTOCOL


def test_mcp_tool_call_returns_structured_content(monkeypatch):
    monkeypatch.setattr(mcp_server, "call_tool", lambda name, arguments: {"contract": "de.business-evidence/1.0"})
    result = mcp_server.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                        "params": {"name": "get_execution_trace", "arguments": {"execution_id": "exe_1"}}})
    assert result["result"]["isError"] is False
    payload = json.loads(result["result"]["content"][0]["text"])
    assert payload["contract"] == "de.business-evidence/1.0"


def test_mcp_signing_key_is_not_a_substitute_for_delegation(monkeypatch):
    monkeypatch.setenv("COGNARA_SIGNING_KEY", "x" * 32)
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "fixture")
    monkeypatch.delenv("COGNARA_MCP_DELEGATION_EVIDENCE_READ", raising=False)
    with pytest.raises(RuntimeError, match="purpose-bound delegation"):
        mcp_server._headers("evidence_read")
    monkeypatch.setenv("COGNARA_MCP_DELEGATION_EVIDENCE_READ", "issued-fixture")
    assert mcp_server._headers("evidence_read")["X-Delegation-Token"] == "issued-fixture"


def test_discovery_uses_authorized_boundary(monkeypatch):
    def request(method, path, *, purpose, payload):
        assert (method, path, purpose) == ("POST", "/internal/v1/services/discover", "application_configuration")
        assert payload == {"channel": "INTERNAL_APPLICATION"}
        return {"items": []}

    monkeypatch.setattr(mcp_server, "_request", request)
    assert mcp_server.call_tool("list_business_capabilities", {}) == {"items": []}


def test_execution_uses_delegated_turn_and_returns_only_references(monkeypatch):
    monkeypatch.setenv("COGNARA_MCP_TURN_ID", "turn_fixture")
    monkeypatch.setenv("COGNARA_MCP_RELEASE_ID", "release_fixture")

    def request(method, path, *, purpose, payload, key):
        assert (method, path, purpose) == ("POST", "/internal/v1/service-executions", "application_turn")
        correlation = payload["correlation_context"]
        assert correlation["turn_id"] == "turn_fixture"
        assert correlation["application_release_id"] == "release_fixture"
        assert correlation["tool_call_id"] == key
        return {"status": "SUCCESS", "service_execution_id": "svc_1",
                "step_executions": [{"execution_id": "exe_1"}], "result": {"private": "not returned"}}

    monkeypatch.setattr(mcp_server, "_request", request)
    assert mcp_server.call_tool("invoke_business_service", {
        "service_id": "replenishment-gap", "version": "v1.1",
        "arguments": {"order_id": "SO1002", "target_quantity": 350},
    }) == {"status": "SUCCESS", "service_execution_id": "svc_1", "execution_ids": ["exe_1"]}


def test_trace_returns_only_matching_business_evidence(monkeypatch):
    view = {"contract": "de.business-evidence/1.0", "execution_id": "exe_1", "status": "SUCCESS"}
    data = {"execution_id": "exe_1", "status": "SUCCESS", "business_evidence": view,
            "actual_dependencies": ["internal-rule"]}
    monkeypatch.setattr(mcp_server, "_request", lambda *_args, **_kw: data)
    assert mcp_server.call_tool("get_execution_trace", {"execution_id": "exe_1"}) == view
    with pytest.raises(RuntimeError, match="Matching business evidence"):
        mcp_server.call_tool("get_execution_trace", {"execution_id": "exe_2"})
    with pytest.raises(ValueError, match="Invalid execution_id"):
        mcp_server.call_tool("get_execution_trace", {"execution_id": "../service"})
