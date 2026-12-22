"""Graph discovery only fans out across release refs and delegates live checks to C1."""

import time

import httpx
import pytest

from business_mcp import mcp_broker, mcp_server


GRAPH, RELATIONAL, UNREFERENCED = (digit * 32 for digit in "abc")
DESCRIBE = "describe_graph_queries"
QUERY = "query_graph_facts"
DESCRIBE_PATH = "/c1/v1/graph-capabilities"
QUERY_PATH = "/c1/v1/graph-query"


def build_broker(assets):
    return mcp_broker.Broker({
        "de_url": "http://127.0.0.1:8034", "abc_url": "http://127.0.0.1:18082",
        "service_token": "operator-only", "client_token": "x" * 43,
        "expires_at": int(time.time()) + 60,
        "delegations": {"application_turn": "delegated"}, "tools": [DESCRIBE, QUERY],
        "graph_asset_ids": assets,
    })


def test_mcp_agent_can_discover_and_send_exact_selector(monkeypatch):
    broker = build_broker([GRAPH, RELATIONAL])
    direction = dict(direction="IN", min_depth=1, max_depth=2, has_neighbors=True)
    descriptor = {
        "asset_id": GRAPH, "status": "AVAILABLE", "predicate": "urn:documents:related",
        "starts": [{"start": "tag:example.org,2026:ledger-A", "business_key": "A", "directions": [direction]}],
        "limits": dict(max_nodes=3, max_edges=2, max_response_bytes=4096, timeout_seconds=2),
    }
    facts = {"nodes": [{"iri": descriptor["starts"][0]["start"]}], "edges": []}
    requests = []

    def upstream(method, url, *, json, headers, **kwargs):
        req = httpx.Request(method, url)
        requests.append((req.url.path, json))
        assert method == "POST" and req.url.port == 18082
        assert headers["Authorization"] == "Bearer operator-only"
        assert headers["X-Delegation-Token"] == "delegated"
        assert headers["X-Invocation-Purpose"] == "application_turn"
        if req.url.path == QUERY_PATH:
            return httpx.Response(200, request=req, json=facts)
        if json["asset_id"] == GRAPH:
            return httpx.Response(200, request=req, json=descriptor)
        return httpx.Response(403, request=req, json={"error": {"code": "AUTHORIZATION_DENIED"}})

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    result = mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": DESCRIBE, "arguments": {}},
    }, invoke=broker.call)["result"]
    assert result["structuredContent"] == {"items": [descriptor]}
    item = result["structuredContent"]["items"][0]
    selector = dict(asset_id=item["asset_id"], start=item["starts"][0]["start"], predicate=item["predicate"],
                    direction=direction["direction"], depth=direction["max_depth"])
    assert broker.call(QUERY, selector) == facts
    assert requests == [(DESCRIBE_PATH, {"asset_id": GRAPH}), (DESCRIBE_PATH, {"asset_id": RELATIONAL}),
                        (QUERY_PATH, selector)]


@pytest.mark.parametrize("status", [401, 404, 429, 503, 504])
def test_discovery_does_not_turn_upstream_failures_into_absence(monkeypatch, status):
    broker = build_broker([GRAPH])

    def upstream(method, url, **_):
        return httpx.Response(status, request=httpx.Request(method, url))

    monkeypatch.setattr(mcp_broker.httpx, "request", upstream)
    with pytest.raises(mcp_server.BusinessToolError):
        broker.call(DESCRIBE, {})


def test_without_trusted_release_scope_or_with_foreign_asset_no_requests_are_sent(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Graph call outside release scope reached upstream")

    monkeypatch.setattr(mcp_broker.httpx, "request", unexpected)
    for assets in (None, [f"{i:032x}" for i in range(mcp_broker.MAX_GRAPH_DISCOVERY_ASSETS + 1)]):
        with pytest.raises(mcp_server.BusinessToolError) as error:
            build_broker(assets).call(DESCRIBE, {})
        assert error.value.code == "INVALID_ARGUMENTS"
    broker = build_broker([GRAPH])
    with pytest.raises(mcp_server.BusinessToolError) as error:
        broker.call(DESCRIBE, {"asset_id": UNREFERENCED})
    assert error.value.code == "SCOPE_DENIED"
    with pytest.raises(mcp_server.BusinessToolError) as error:
        broker.call(QUERY, {"asset_id": UNREFERENCED, "start": "urn:A", "predicate": "urn:p",
                            "direction": "OUT", "depth": 1})
    assert error.value.code == "SCOPE_DENIED"
