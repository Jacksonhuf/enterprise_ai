"""Verify HTTPS MCP from a client machine without printing credentials or facts."""

import argparse
from decimal import Decimal
import re
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def check_anonymous_route(client, url, headers, init):
    response = client.post(url, headers=headers, json=init)
    content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
    if content_type == "text/html" and response.is_success:
        raise SystemExit("MCP route not active: POST returned HTML (check Tunnel path precedence)")
    if response.status_code != 401:
        raise SystemExit(f"Expected anonymous HTTP 401, got {response.status_code}")
    if not response.headers.get("www-authenticate", "").strip().lower() == "bearer":
        raise SystemExit("Anonymous response lacks the MCP Bearer challenge; check the upstream route")


def parse_quantity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,64}(?:\.[0-9]{1,64})?", value):
        raise SystemExit("Expected a nonnegative decimal quantity")
    return Decimal(value)


def check_order_fact(call, asset_id, subject, expected_quantity):
    """Opt-in scoped read: use live catalog, never infer authority from a fixture."""
    expected = parse_quantity(expected_quantity)
    catalog = call("describe_relational_queries", {"asset_id": asset_id})["relational_query_catalog"]
    config = catalog["config"]
    if config["key"]["asset_id"] != asset_id:
        raise SystemExit("Unexpected asset configuration")
    payload = {"config": config, "query": {"object_item": "customer-order", "operation": "LIST",
               "field_item": "customer-order.quantity", "subject": subject}}
    fact = call("query_relational_facts", payload)
    meta = fact.get("meta")
    if (not isinstance(meta, dict) or meta.get("config") != config
            or type(meta.get("mapping_revision")) is not int or meta["mapping_revision"] < 1
            or not isinstance(meta.get("scope_ref"), str) or not meta["scope_ref"]
            or not isinstance(meta.get("call_id"), str) or not re.fullmatch(r"mcp_[0-9a-f]{32}", meta["call_id"])
            or not isinstance(meta.get("generated"), dict)
            or not isinstance(meta["generated"].get("submitted_sparql_digest"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", meta["generated"]["submitted_sparql_digest"])):
        raise SystemExit("Missing or mismatched C2 execution receipt")
    rows = fact.get("rows")
    if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
            or set(rows[0]) != {"subject", "value"} or rows[0]["subject"] != subject
            or meta.get("has_more") is not False
            or parse_quantity(rows[0]["value"]) != expected):
        raise SystemExit("Order quantity or completeness did not match the independent source")
    print("PASS: exact scoped order fact agrees with independent source; no service executed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Verified HTTPS /mcp URL")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--token-file", type=Path)
    mode.add_argument("--route-only", action="store_true", help="Check TLS and anonymous routing without credentials")
    parser.add_argument("--order-fact", nargs=3, metavar=("ASSET", "SUBJECT_IRI", "SOURCE_QUANTITY"),
                        help="Opt in to one authorized and independently reconciled order quantity read")
    args = parser.parse_args()
    if args.order_fact and args.route_only:
        parser.error("--order-fact requires --token-file")
    url = urlsplit(args.url)
    if (url.scheme != "https" or url.path != "/mcp" or not url.hostname
            or url.username is not None or url.password is not None or url.query or url.fragment):
        parser.error("Expected an HTTPS /mcp URL without embedded credentials")
    headers = {"Accept": "application/json, text/event-stream"}
    with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "enterprise-mcp-remote-smoke", "version": "1"}}}
        check_anonymous_route(client, args.url, headers, init)
        if args.route_only:
            print("PASS: TLS and anonymous HTTP 401 with Bearer challenge; authenticated MCP and business data not tested")
            return
        token = args.token_file.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token):
            parser.error("An authorized client token is required")
        headers["Authorization"] = "Bearer " + token
        response = client.post(args.url, headers=headers, json=init)
        response.raise_for_status()
        protocol = response.json()["result"]["protocolVersion"]
        headers["MCP-Protocol-Version"] = protocol
        response = client.post(args.url, headers=headers,
                               json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        if response.status_code != 202:
            raise SystemExit("Initialization notification did not return 202")
        response = client.post(args.url, headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        response.raise_for_status()
        tools = {item["name"] for item in response.json()["result"]["tools"]}
        if "discover_business_assets" not in tools:
            raise SystemExit("Authorized asset discovery is missing")
        request_id = 2

        def call(name, arguments):
            nonlocal request_id
            request_id += 1
            response = client.post(args.url, headers=headers, json={"jsonrpc": "2.0", "id": request_id,
                                   "method": "tools/call", "params": {"name": name, "arguments": arguments}}, timeout=175)
            response.raise_for_status()
            reply = response.json()
            result = reply.get("result", {})
            if (reply.get("id") != request_id or result.get("isError") is not False
                    or not isinstance(result.get("structuredContent"), dict)):
                raise SystemExit(f"MCP tool {name} did not return a usable authorized result")
            return result["structuredContent"]

        if not call("discover_business_assets", {}).get("items"):
            raise SystemExit("Asset discovery returned no authorized assets")
        print(f"PASS: TLS, anonymous denial, MCP {protocol}, {len(tools)} tools, authorized asset discovery")
        if args.order_fact:
            check_order_fact(call, *args.order_fact)


if __name__ == "__main__":
    main()
