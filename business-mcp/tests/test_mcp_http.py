from fastapi.testclient import TestClient

from business_mcp.mcp_http import create_app


def test_http_auth_and_rpc():
    calls = []

    def invoke(name, args):
        calls.append((name, args))
        return {"value": 200}

    token = "b" * 43
    client = TestClient(create_app(token, invoke=invoke))
    headers = {"Authorization": "Bearer " + token, "MCP-Protocol-Version": "2025-06-18"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "list_business_capabilities", "arguments": {}}}
    assert client.post("/mcp", json=body).status_code == 401
    assert client.post("/mcp", json=body, headers={**headers, "Origin": "http://localhost"}).status_code == 403
    assert calls == []
    init = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 0, "method": "initialize",
                                                      "params": {"protocolVersion": "2025-06-18"}})
    assert init.json()["result"]["protocolVersion"] == "2025-06-18"
    assert client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    assert client.get("/mcp", headers=headers).status_code == 405
    response = client.post("/mcp", headers=headers, json=body)
    assert response.json()["result"]["structuredContent"] == {"value": 200}
    assert calls == [("list_business_capabilities", {})]
