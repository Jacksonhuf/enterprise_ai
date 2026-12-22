"""MCP contract and delegation coverage for the read-only A4 bundle."""

import json
import time
from contextlib import contextmanager

import httpx
import pytest
from jsonschema import Draft202012Validator

from business_mcp import mcp_broker, mcp_context_bundle as bundle, mcp_server


MODEL, RULE, RESOURCE = (f"{number:032x}" for number in (11, 12, 13))
PIN = {"version": "v1", "digest": "1" * 64, "activation_revision": 5}
MODEL_PIN = {**PIN, "iri": "urn:studio:Exhibit", "semantic_kind": "CLASS"}
MODEL_REF = {"asset_id": MODEL, "exact": MODEL_PIN}
RULE_REF = {"asset_id": RULE, "exact": PIN}
RESOURCE_REF = {"asset_id": RESOURCE, "resource_revision": 2, "activation_revision": 7}
ARGS = {"references": [MODEL_REF, {"asset_id": RULE}]}
SECRET = "private upstream details"


def document():
    return {
        "contract_revision": bundle.REVISION, "status": "OK", "view": "CONSUMER", "level": "STANDARD",
        "depth": 1, "observed_at": "2026-12-22T01:00:00.120001+00:00", "primary": [MODEL_REF, RULE_REF],
        "contents": [
            {"reference": MODEL_REF, "asset_kind": "B1_MODEL", "source": "B1/TTL", "untrusted": True,
             "label": "馆藏模型", "roles": ["PRIMARY"], "content": {
                "sections": [{"kind": "NAME", "text": "馆藏展品", "language": "zh", "source": "B1/TTL.labels"}],
                "unit": {"iri": MODEL_PIN["iri"], "kinds": ["CLASS"], "domains": [], "ranges": [],
                         "superclasses": []},
                "local_structure": [], "local_structure_limited": False,
             }},
            {"reference": RULE_REF, "asset_kind": "B2_RULE", "source": "B2.3/definition", "untrusted": True,
             "label": "入馆规则", "roles": ["PRIMARY"], "content": {
                "name": "入馆规则", "definition": "专业定义", "domain": "museum", "applicability": "开放时间",
                "decision": "待复核", "outcomes": "复核记录", "source_note": None,
                "parameters": [{"name": "day", "datatype": "date"}],
             }},
            {"reference": RESOURCE_REF, "asset_kind": "C1_RESOURCE", "source": "C1/registry", "untrusted": True,
             "label": "馆藏登记", "roles": ["PROFESSIONAL_DEPENDENCY"], "resource_kind": "RELATIONAL",
             "supply_mode": "REFERENCED"},
        ],
        "relations": [{"source": RULE_REF, "target": RESOURCE_REF, "included": True,
                       "kind": "PROFESSIONAL_REFERENCE", "role": "PROFESSIONAL_DEPENDENCY",
                       "authority": "B2/definition", "position": "asset", "purpose": "定义来源",
                       "necessity": "REQUIRED", "untrusted": True}],
        "followup": [], "completeness": "LIMITED", "truncated": True, "limits": ["BUDGET"], "warnings": ["BUDGET"],
    }


@pytest.fixture
def broker():
    return mcp_broker.Broker({
        "de_url": "http://127.0.0.1:8034", "abc_url": "http://127.0.0.1:18082",
        "service_token": "service-only", "client_token": "x" * 43, "expires_at": int(time.time()) + 60,
        "delegations": {"application_turn": "turn-only", "application_configuration": "configuration-only"},
        "service_refs": [{"service_id": "allowed", "version": "v1"}],
        "tools": [bundle.TOOL, "list_business_capabilities"],
    })


def call(broker, args=ARGS, protocol=mcp_server.PROTOCOL):
    return mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": bundle.TOOL, "arguments": args}}, protocol, invoke=broker.call)["result"]


def stream(monkeypatch, *, data=None, status=200, content=None, mime="application/json"):
    requests = []

    @contextmanager
    def request(method, url, **kwargs):
        requests.append((method, url, kwargs))
        yield httpx.Response(status, content=content, json=data, headers={"content-type": mime})

    monkeypatch.setattr(mcp_broker.httpx, "stream", request)
    return requests


def assert_error(result, code):
    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == code
    assert result["structuredContent"]["error"]["unknown_outcome"] is False
    assert SECRET not in json.dumps(result)


def test_exact_delegation_and_unmodified_structured_bundle(broker, monkeypatch):
    data = document()
    requests = stream(monkeypatch, data=data)
    schemas = next(row for row in mcp_server.tool_definitions() if row["name"] == bundle.TOOL)
    for key in ("inputSchema", "outputSchema"):
        Draft202012Validator.check_schema(schemas[key])
    args = {**ARGS, "budget": {"units": 3, "relations": 2, "response_bytes": 10_000, "seconds": 2}}
    result = call(broker, args)
    assert result["isError"] is False
    assert result["structuredContent"] == json.loads(result["content"][0]["text"]) == data
    Draft202012Validator(schemas["outputSchema"]).validate(result["structuredContent"])
    [(method, url, request)] = requests
    assert (method, url) == ("POST", "http://127.0.0.1:18082/api/a4/context-bundle")
    assert request["json"] == args | {"view": "CONSUMER"}
    assert request["headers"].items() >= {
        "Authorization": "Bearer service-only", "X-Delegation-Token": "turn-only",
        "X-Invocation-Purpose": "application_turn", "Accept-Encoding": "identity",
    }.items()
    assert request["headers"]["X-Request-ID"].startswith("mcp_")
    assert "Idempotency-Key" not in request["headers"]
    assert request["follow_redirects"] is request["trust_env"] is False
    assert request["timeout"] == 7
    legacy = call(broker, args, "2024-11-05")
    assert "structuredContent" not in legacy and json.loads(legacy["content"][0]["text"]) == data


def test_summary_and_duplicate_roots(broker, monkeypatch):
    data = document()
    data.update(level="SUMMARY", contents=data["contents"][:2], relations=[], limits=["SUMMARY_ONLY"],
                warnings=[], truncated=False)
    for row in data["contents"]:
        row.pop("content")
    stream(monkeypatch, data=data)
    result = call(broker, {"level": "SUMMARY", "references": [*ARGS["references"], MODEL_REF]})
    assert result["structuredContent"] == data


@pytest.mark.parametrize("changes", [
    {"view": "GOVERNANCE"}, {"level": "EXECUTION_CONTEXT"}, {"tenant_id": "other"}, {"depth": 1.0},
    {"depth": 3}, {"include_related": 1}, {"budget": {"response_bytes": 196_609}}, {"budget": {"seconds": True}},
    {"references": []}, {"references": [MODEL_REF] * 9}, {"references": [{"asset_id": MODEL + "\n"}]},
    {"references": [{"asset_id": MODEL, "steps": ["S1"] * 13}]},
    {"references": [{"asset_id": MODEL, "steps": ["S1"]}], "level": "SUMMARY"},
    {"references": [{"asset_id": MODEL, "exact": {**PIN, "iri": "urn:only-iri"}}]},
    {"references": [{"asset_id": MODEL, "exact": {**PIN, "annotation_revision": 2}}]},
    {"references": [{"asset_id": MODEL, "exact": {**PIN, "source_url": SECRET}}]},
    {"references": [{"asset_id": MODEL, "exact": {**MODEL_PIN, "iri": "urn:" + "藏" * 1000},
                     "steps": ["x" * 64] * 12, "perspectives": ["v" * 64] * 12}] * 8},
])
def test_invalid_input_never_reaches_abc(broker, monkeypatch, changes):
    requests = stream(monkeypatch, data=document())
    args = ARGS | changes
    assert_error(call(broker, args), "INVALID_ARGUMENTS")
    with pytest.raises(mcp_server.BusinessToolError, match="arguments are invalid"):
        broker.call(bundle.TOOL, args)
    assert requests == []


def test_scope_and_expiry_do_not_reach_abc(broker, monkeypatch):
    requests = stream(monkeypatch, data=document())
    broker.tools = {"list_business_capabilities"}
    assert_error(call(broker), "SCOPE_DENIED")
    broker.expires_at = int(time.time())
    assert_error(call(broker), "GRANT_EXPIRED")
    assert requests == []


@pytest.mark.parametrize("change", [
    lambda d: d.update(contract_revision="a4.context-bundle.consumer.v2"),
    lambda d: d.update(level="SUMMARY"),
    lambda d: d.update(depth=2),
    lambda d: d.update(observed_at=SECRET),
    lambda d: d.update(execution=SECRET),
    lambda d: d.pop("completeness"),
    lambda d: d.update(primary=[RULE_REF, MODEL_REF]),
    lambda d: d["contents"][1]["content"].update(expression=SECRET),
    lambda d: d["contents"][2].update(credential_ref=SECRET),
    lambda d: d["relations"][0].update(untrusted=False),
])
def test_invalid_or_unexpected_response_is_not_forwarded(broker, monkeypatch, change):
    data = document()
    change(data)
    stream(monkeypatch, data=data)
    assert_error(call(broker), "BAD_UPSTREAM_RESPONSE")


@pytest.mark.parametrize(("status", "code"), [(400, "INVALID_ARGUMENTS"), (401, "SCOPE_DENIED"),
    (403, "SCOPE_DENIED"), (404, "SCOPE_DENIED"), (413, "CONTEXT_BUNDLE_LIMIT"),
    (503, "BAD_UPSTREAM_RESPONSE"), (504, "CONTEXT_READ_TIMEOUT")])
def test_upstream_error_is_sanitized(broker, monkeypatch, status, code):
    stream(monkeypatch, status=status, data={"error": {"message": SECRET}})
    assert_error(call(broker), code)
    assert mcp_server.broker_error(httpx.Response(status, json={"error": {"code": code}}), bundle.TOOL).code == code


def test_response_wire_and_requested_budgets(broker, monkeypatch):
    stream(monkeypatch, data=document())
    for limit in ({"units": 2}, {"response_bytes": 20}):
        assert_error(call(broker, {**ARGS, "budget": limit}), "BAD_UPSTREAM_RESPONSE")
    stream(monkeypatch, content=b'{"status":"OK","status":"OTHER"}')
    assert_error(call(broker), "BAD_UPSTREAM_RESPONSE")
    stream(monkeypatch, data=document(), mime="text/html")
    assert_error(call(broker), "BAD_UPSTREAM_RESPONSE")


def test_physical_read_timeout_is_not_uncertain_execution(broker, monkeypatch):
    def timed_out(*args, **kwargs):
        raise httpx.ReadTimeout(SECRET)

    monkeypatch.setattr(mcp_broker.httpx, "stream", timed_out)
    assert_error(call(broker), "CONTEXT_READ_TIMEOUT")
