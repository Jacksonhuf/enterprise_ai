import json
import base64

from app import mcp_server


def test_mcp_initialize_and_tools_list():
    initialized = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert initialized["result"]["protocolVersion"] == mcp_server.PROTOCOL
    assert initialized["result"]["serverInfo"]["name"] == mcp_server.SERVER_NAME
    listed = mcp_server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = [tool["name"] for tool in listed["result"]["tools"]]
    assert names == ["list_business_capabilities", "invoke_business_service", "get_execution_trace"]


def test_mcp_tool_call_returns_structured_content(monkeypatch):
    monkeypatch.setattr(mcp_server, "call_tool", lambda name, arguments: {"contract": "de.business-evidence/1.0"})
    result = mcp_server.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                        "params": {"name": "get_execution_trace", "arguments": {"execution_id": "exe_1"}}})
    assert result["result"]["isError"] is False
    payload = json.loads(result["result"]["content"][0]["text"])
    assert payload["contract"] == "de.business-evidence/1.0"


def test_mcp_delegation_token_is_signed_hs256(monkeypatch):
    monkeypatch.setenv("COGNARA_SIGNING_KEY", "x" * 32)
    token = mcp_server.delegation_token()
    header, body, signature = token.split(".")
    assert json.loads(base64.urlsafe_b64decode(header + "=="))["alg"] == "HS256"
    assert json.loads(base64.urlsafe_b64decode(body + "=="))["audience"] == "cognitive-business"
    assert signature
