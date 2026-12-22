"""Protocol, broker authorization and structured tool result regressions."""
import json
import subprocess
import sys
import time

import httpx
import pytest
from jsonschema import ValidationError

from business_mcp import mcp_broker, mcp_query_catalog, mcp_server


def rpc(method, params=None, protocol=mcp_server.PROTOCOL):
    return mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": method,
                                      "params": params or {}}, protocol)


def test_protocol_negotiation_and_tools():
    for version in ("2024-11-05", "2025-06-18"):
        assert rpc("initialize", {"protocolVersion": version})["result"]["protocolVersion"] == version
        tools = rpc("tools/list", protocol=version)["result"]["tools"]
        assert {tool["name"] for tool in tools} == set(mcp_broker.PURPOSES)
        assert all(("outputSchema" in tool) == (version >= "2025-06-18") for tool in tools)


def test_standalone_stdio_entrypoint():
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    child = subprocess.run(
        [sys.executable, "-B", "-m", "business_mcp.mcp_server"],
        input="\n".join(map(json.dumps, messages)) + "\n",
        capture_output=True, text=True, check=True, timeout=10,
    )
    assert not child.stderr
    initialize, listing = map(json.loads, child.stdout.splitlines())
    assert initialize["result"]["protocolVersion"] == "2025-06-18"
    assert {tool["name"] for tool in listing["result"]["tools"]} == set(mcp_broker.PURPOSES)


def test_tool_result_is_native_and_text_compatible(monkeypatch):
    data = {"rows": [{"value": "华南渠道客户"}]}
    monkeypatch.setattr(mcp_server, "call_tool", lambda *_: data)
    params = {"name": "list_business_capabilities", "arguments": {}}
    result = rpc("tools/call", params)["result"]
    assert result["structuredContent"] == data
    assert json.loads(result["content"][0]["text"]) == data
    assert "structuredContent" not in rpc("tools/call", params, "2024-11-05")["result"]


def test_rejects_raw_query_and_duplicates():
    with pytest.raises(ValidationError):
        mcp_server.validate_call("query_graph_facts", {"cypher": "MATCH (n) RETURN n"})
    with pytest.raises(ValueError):
        mcp_server.strict_json('{"name":"a","name":"b"}')


def test_timeout_does_not_claim_service_rejected(monkeypatch):
    def timeout(*_):
        raise httpx.ReadTimeout("internal detail")

    monkeypatch.setattr(mcp_server, "call_tool", timeout)
    result = rpc("tools/call", {"name": "invoke_business_service", "arguments": {
        "service_id": "example", "version": "v1", "arguments": {},
    }})["result"]
    assert result["isError"]
    assert "outcome is unknown" in result["content"][0]["text"]
    assert "Do not automatically retry" in result["content"][0]["text"]


def test_local_profile_uses_the_live_mapping_revision():
    asset = "a" * 32
    ref = {"asset_id": asset, "mapping_id": "sales",
           "revision": 7, "digest": "a" * 64}
    context = {"execution": {"references": {"config_ref": ref}}}
    config = {"key": {"asset_id": asset, "mapping_id": "sales"}, "revision": 7, "digest": "a" * 64}
    selector = {"object_item": "record", "field_item": "record.qty", "operation": "LIST", "subjects": ["urn:sales:123"]}
    manifest = {"config": config, "scope": {"tenant_id": "42", "users": ["42/user"],
                 "applications": ["42/app"], "queries": [selector]}}
    catalog = mcp_query_catalog.query_catalog(manifest, tenant="42", user="user", application="app", assets={asset})
    assert mcp_query_catalog.active_query_catalog(context, catalog) == {"config": config, "selectors": [selector]}
    assert mcp_query_catalog.query_catalog(manifest, tenant="42", user="other", application="app", assets={asset}) == {}
    assert mcp_query_catalog.active_query_catalog({}, catalog) is None
    manifest["scope"]["application_queries"] = {"42/app": []}
    denied = mcp_query_catalog.query_catalog(manifest, tenant="42", user="user", application="app", assets={asset})
    assert denied[asset]["selectors"] == []
    wider = dict(selector, subjects=["urn:sales:123", "urn:sales:456"])
    manifest["scope"]["application_queries"]["42/app"] = [wider]
    scoped = mcp_query_catalog.query_catalog(manifest, tenant="42", user="user", application="app", assets={asset})
    assert scoped[asset]["selectors"] == [wider]
    assert manifest["scope"]["queries"] == [selector]
    ref["revision"] = 8
    assert mcp_query_catalog.active_query_catalog(context, catalog) is None


def test_broker_limits_tools_and_returns_service_rows(monkeypatch):
    now = int(time.time())
    cfg = {"de_url": "http://127.0.0.1:8034", "abc_url": "http://127.0.0.1:18082",
           "service_token": "operator-only", "client_token": "x" * 43,
           "expires_at": now + 60, "release_id": "release", "turn_id": "turn",
           "delegations": {"application_turn": "delegation"},
           "tools": ["invoke_business_service"]}
    broker = mcp_broker.Broker(cfg)
    assert broker.authorized("Bearer " + cfg["client_token"])
    assert not broker.authorized("Bearer " + cfg["service_token"])
    with pytest.raises(mcp_server.BusinessToolError) as denied:
        broker.call("list_business_capabilities", {})
    assert denied.value.code == "SCOPE_DENIED"
    data = {"status": "SUCCESS", "service_execution_id": "svc_1",
            "result": {"rows": [["芯片", "276.6"]]},
            "step_executions": [{"execution_id": "exe_1"}]}
    monkeypatch.setattr(broker, "_request", lambda *args, **kwargs: data)
    result = broker.call("invoke_business_service", {
        "service_id": "replenishment-gap", "version": "v1.1", "arguments": {},
    })
    assert result["result"] == data["result"]
    assert result["execution_ids"] == ["exe_1"]
    broker.expires_at = now
    assert not broker.authorized("Bearer " + cfg["client_token"])


def test_service_discovery_options_preserve_default_and_filtered_page_cursor(monkeypatch):
    name = "list_business_capabilities"
    broker = mcp_broker.Broker({
        "de_url": "http://127.0.0.1:8034", "abc_url": "http://127.0.0.1:18082",
        "service_token": "service-only", "client_token": "x" * 43, "expires_at": int(time.time()) + 60,
        "delegations": {"application_turn": "turn-only"}, "tools": [name],
        "service_refs": [{"service_id": "allowed", "version": "v1"}],
    })
    requests = []

    def upstream(method, url, *, json, headers, **kwargs):
        assert (method, url) == ("POST", "http://127.0.0.1:8034/internal/v1/services/discover")
        assert headers["X-Invocation-Purpose"] == "application_turn"
        requests.append(json)
        row = {"service_id": "allowed" if json.get("cursor") == "20" else "out-of-release", "service_version": "v1"}
        return httpx.Response(200, json={"items": [row], "next_cursor": None if json.get("cursor") else "20"})

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    assert broker.call(name, {}) == {"items": [], "next_cursor": "20"}
    first = broker.call(name, {"query": "馆藏", "limit": 1})
    assert first == {"items": [], "next_cursor": "20"}
    second = broker.call(name, {"query": "馆藏", "limit": 1, "cursor": first["next_cursor"]})
    assert second == {"items": [{"service_id": "allowed", "service_version": "v1"}], "next_cursor": None}
    assert requests == [
        {"channel": "INTERNAL_APPLICATION"}, {"channel": "INTERNAL_APPLICATION", "query": "馆藏", "limit": 1},
        {"channel": "INTERNAL_APPLICATION", "query": "馆藏", "limit": 1, "cursor": "20"},
    ]
    for args in ({"channel": "UNTRUSTED"}, {"query": "q" * 257}, {"limit": 101}, {"limit": 1.0},
                 {"cursor": "x" * 2049}, {"cursor": ""}):
        with pytest.raises(mcp_server.BusinessToolError, match="arguments are invalid"):
            broker.call(name, args)
    assert len(requests) == 3
