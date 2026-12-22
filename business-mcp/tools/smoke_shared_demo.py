"""Fail-closed acceptance gate for the local shared demo MCP over stdio."""

import argparse
import json
import os
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from business_mcp.release_info import SERVER_VERSION


REQUIRED_TOOLS = {
    "discover_business_assets", "get_asset_context", "get_business_context_bundle", "describe_relational_queries",
    "query_relational_facts", "describe_graph_queries", "query_graph_facts",
    "list_business_capabilities", "invoke_business_service", "get_execution_trace",
}
EXPECTED_ORDERS = {"SO1001": 180, "SO1002": 200, "SO1003": 120, "SO1004": 90}
FG_A100 = {"芯片": ("285.6", "60", "225.6"), "电路板": ("282.8", "320", "0"),
           "外壳": ("280", "260", "20"), "测试套件": ("280", "220", "60")}
EXPECTED_MATERIALS = {
    "SO1001": FG_A100, "SO1002": FG_A100,
    "SO1003": {"电路板": ("180", "320", "0"), "外壳": ("180", "260", "0")},
    "SO1004": {"COMP_PANEL_C": ("294", "80", "214"), "外壳": ("280", "260", "20")},
}


def verify_service_evidence(result, evidence, order):
    assert result["status"] == evidence["status"] == "SUCCESS"
    assert len(result["execution_ids"]) == 1 and result["execution_ids"][0] == evidence["execution_id"]
    rows = result["result"]["rows"]
    assert len(rows) == len(EXPECTED_MATERIALS[order])
    assert {label: tuple(map(Decimal, values)) for label, *values in rows} == {
        label: tuple(map(Decimal, values)) for label, values in EXPECTED_MATERIALS[order].items()}
    assert evidence["answer"]["rows"] == rows
    assert evidence["contract"] == "de.business-evidence/1.0"
    assert re.fullmatch(r"sha256:[a-f0-9]{64}", evidence["verification"]["result_digest"])
    assert [step["order"] for step in evidence["flow"]] == [1, 2, 3, 4]
    assert order in evidence["flow"][0]["result"]
    assert any(src.get("as_of") == "2026-04-02" for step in evidence["flow"] for src in step.get("data_sources", []))
    assert evidence["basis"]["limits"]


def envelopes(process):
    seq = 0

    def rpc(method, params):
        nonlocal seq
        seq += 1
        request = dict(jsonrpc="2.0", id=seq, method=method, params=params)
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()
        response = json.loads(process.stdout.readline())
        assert response["id"] == seq
        return response["result"]

    init = rpc("initialize", {"protocolVersion": "2025-06-18"})
    assert init["protocolVersion"] == "2025-06-18"
    assert init["serverInfo"]["version"] == SERVER_VERSION
    process.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    process.stdin.flush()
    assert REQUIRED_TOOLS <= {tool["name"] for tool in rpc("tools/list", {})["tools"]}
    print(f"HANDSHAKE AND REQUIRED TOOLS PASS ({SERVER_VERSION})", flush=True)

    def call(name, arguments, *, error_code=None):
        result = rpc("tools/call", {"name": name, "arguments": arguments})
        structured = result["structuredContent"]
        if error_code:
            assert result["isError"] and structured["error"]["code"] == error_code, result
            assert json.loads(result["content"][0]["text"]) == structured
        else:
            assert not result["isError"], result
        return structured

    return call


def verify(call, asset_id, run_services):
    assert any(item.get("asset_id") == asset_id for item in call("discover_business_assets", {})["items"])
    call("get_asset_context", {"asset_id": asset_id, "level": "SUMMARY"})
    bundle = call("get_business_context_bundle", {"references": [{"asset_id": asset_id}], "level": "STANDARD"})
    assert bundle["contract_revision"] == "a4.context-bundle.consumer.v1"
    assert bundle["completeness"] in {"COMPLETE", "LIMITED"} and bundle["contents"]
    print("A4 GOVERNED BUSINESS CONTEXT BUNDLE PASS", flush=True)
    catalog = call("describe_relational_queries", {"asset_id": asset_id})["relational_query_catalog"]
    config = catalog["config"]
    scope = next(row for row in catalog["selectors"] if row.get("field_item") == "customer-order.quantity")
    query = {k: scope[k] for k in ("object_item", "field_item", "operation")}
    first = call("query_relational_facts", {"config": config, "query": {**query, "limit": 2}})
    second = call("query_relational_facts", {"config": config, "query": {**query, "limit": 2, "offset": 2}})
    assert first["meta"]["has_more"] and not second["meta"]["has_more"]
    rows = [row for page in (first, second) for row in page["rows"]]
    assert len(first["rows"]) == len(second["rows"]) == 2
    assert {row["subject"]: Decimal(row["value"]) for row in rows} == {
        f"urn:abc-val:customer-order/{key}": Decimal(value) for key, value in EXPECTED_ORDERS.items()}
    call("query_relational_facts", {"config": config, "query": {**query, "subject": "urn:abc-val:customer-order/NOT_IN_SCOPE"}},
         error_code="SCOPE_DENIED")
    call("query_relational_facts", {"config": config, "query": {**query, "subject": []}}, error_code="INVALID_ARGUMENTS")
    print("PAGINATION AND STRUCTURED ERRORS PASS", flush=True)

    graphs = call("describe_graph_queries", {})
    entry = next(item for item in graphs["items"] if any(s["business_key"] == "BL-02" for s in item["starts"]))
    start = next(s for s in entry["starts"] if s["business_key"] == "BL-02")
    direction = next(d for d in start["directions"] if d["direction"] == "OUT" and d["has_neighbors"])
    graph_args = {"asset_id": entry["asset_id"], "predicate": entry["predicate"],
                  "start": start["start"], "direction": direction["direction"], "depth": direction["min_depth"]}
    facts = call("query_graph_facts", graph_args)
    assert len(facts["edges"]) == 2 and facts["proof"] and facts["complete"] is True
    assert {node["key"]: node["properties"].get("status") for node in facts["nodes"]
            if node["key"] != "BL-02"} == {"ALT-01": "APPROVED", "ALT-02": "REJECTED"}
    call("query_graph_facts", {**graph_args, "start": "urn:test:outside"}, error_code="SCOPE_DENIED")
    if direction["max_depth"] < 8:
        call("query_graph_facts", {**graph_args, "depth": direction["max_depth"] + 1}, error_code="GRAPH_LIMIT")
    inverse = next(s for s in entry["starts"] if s["business_key"] == "ALT-01")
    inbound = next(d for d in inverse["directions"] if d["direction"] == "IN" and d["has_neighbors"])
    reverse = call("query_graph_facts", {**graph_args, "start": inverse["start"], "direction": "IN",
                                         "depth": inbound["min_depth"]})
    assert reverse["complete"] is True and reverse["proof"] == facts["proof"]
    assert len(reverse["edges"]) == 1 and {n["key"] for n in reverse["nodes"]} == {"ALT-01", "BL-02"}
    print("GRAPH DISCOVERY, LIVE READ AND SCOPE DENIAL PASS", flush=True)
    services = call("list_business_capabilities", {})["items"]
    service = next(s for s in services if s["service_id"] == "replenishment-gap" and s["service_version"] == "v1.2")
    ref = {"service_id": service["service_id"], "version": service["service_version"]}
    call("invoke_business_service", {**ref, "arguments": {"order_id": "SO1002", "target_quantity": -1}},
         error_code="INVALID_ARGUMENTS")
    if not run_services:
        print("READ-ONLY PASS; real executions not tested, not a release acceptance", flush=True)
        return
    for order in EXPECTED_ORDERS:
        result = call("invoke_business_service", {**ref, "arguments": {"order_id": order, "target_quantity": 300}})
        assert result["status"] == "SUCCESS", result
        eid = result["execution_ids"][0]
        verify_service_evidence(result, call("get_execution_trace", {"execution_id": eid}), order)
        print(order, "SERVICE AND EVIDENCE PASS", eid, flush=True)
    print("FULL LOCAL BACKEND ACCEPTANCE PASS", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--run-services", action="store_true", help="Perform four actual business executions")
    args = parser.parse_args()
    with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8",
                          env={**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(args.token_file)}) as process:
        try:
            verify(envelopes(process), args.asset_id, args.run_services)
        finally:
            process.stdin.close()


if __name__ == "__main__":
    main()
