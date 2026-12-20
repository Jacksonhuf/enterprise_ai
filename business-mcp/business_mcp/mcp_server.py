"""Standalone business MCP over newline-delimited UTF-8 stdio."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from jsonschema import Draft202012Validator

PROTOCOL = "2025-06-18"
PROTOCOLS = {"2024-11-05", "2025-03-26", PROTOCOL, "2025-11-25"}
SERVER_NAME = "d-e-abc-business-gateway"
MAX_LINE = 1_048_576
ERROR = "The business request was denied, failed, or returned no usable evidence."
CLIENT_TIMEOUT = 160


class BusinessToolError(Exception):
    """Safe error category returned by the local broker."""


def obj(properties, *required):
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False}


def text(max_length=128, **constraints):
    return {"type": "string", "minLength": 1, "maxLength": max_length, **constraints}


def integer(minimum, maximum=2**63 - 1):
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


ASSET = text(32, pattern="^[0-9a-f]{32}$")
DIGEST = text(64, pattern="^[0-9a-f]{64}$")
TOKEN = text(64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")
IRI = text(1024, pattern=r"^(urn:|https?://)[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+$")
EXACT = obj({"version": text(), "digest": DIGEST, "activation_revision": integer(1),
             "iri": IRI, "semantic_kind": text(), "annotation_revision": integer(1)},
            "version", "digest", "activation_revision")
CONFIG = obj({"key": obj({"asset_id": ASSET, "mapping_id": TOKEN}, "asset_id", "mapping_id"),
              "revision": integer(1), "digest": DIGEST}, "key", "revision", "digest")
QUERY = obj({"object_item": TOKEN, "field_item": TOKEN, "subject": IRI,
             "operation": {"enum": ["LIST", "COUNT"]}, "descending": {"type": "boolean"},
             "limit": integer(1), "offset": integer(0)}, "object_item")
TOOLS = {
    "list_business_capabilities": ("Discover authorized published E services and input parameters. This is not the catalog of queryable records or ontology concepts.", obj({})),
    "invoke_business_service": ("Invoke a published service only when it matches the requested action and all required inputs are known. Never invent missing inputs or use a calculation to look up stored facts. Use returned D execution IDs to read evidence.",
        obj({"service_id": text(), "version": text(), "arguments": {"type": "object"}},
            "service_id", "version", "arguments")),
    "get_execution_trace": ("Read matching structured D business evidence for one execution ID.",
        obj({"execution_id": text(pattern=r"^[A-Za-z0-9_-]+$")}, "execution_id")),
    "discover_business_assets": ("Discover authorized A/B/C assets in the A4 consumer catalog.",
        obj({"query": text(120), "domain": text(80), "kind": text(64),
             "cursor": text(512), "limit": integer(1, 20)})),
    "get_asset_context": ("Read A4 business definitions. EXECUTION_CONTEXT may include relational_query_catalog with executable C2 config, selectors and authorized subjects. Ontology terms and query resource IDs are not service IDs.",
        obj({"asset_id": ASSET, "level": {"enum": ["SUMMARY", "STANDARD", "EXECUTION_CONTEXT"]},
              "exact": EXACT}, "asset_id")),
    "describe_relational_queries": ("Discover executable C2 query parameters for an asset. Returns the exact active config, permitted object and field identifiers, operations and subjects. For stored facts such as order quantity, use this after asset discovery, then call query_relational_facts; do not invoke a calculation service.",
        obj({"asset_id": ASSET}, "asset_id")),
    "query_relational_facts": ("Read an existing business fact (such as a stored status, date or quantity). Use describe_relational_queries to obtain config and an exact selector, using one matching authorized subject. Do not substitute ontology class labels or use a calculation service for a stored fact.",
        obj({"config": CONFIG, "query": QUERY}, "config", "query")),
    "query_graph_facts": ("Read a bounded C1 graph slice using an authorized asset, start IRI, and predicate IRI.",
        obj({"asset_id": ASSET, "start": IRI, "predicate": IRI, "direction": {"enum": ["OUT", "IN"]},
             "depth": integer(1, 8)}, "asset_id", "start", "predicate", "direction", "depth")),
}


def validate_call(name, arguments):
    if not isinstance(name, str) or name not in TOOLS:
        raise ValueError("Unknown tool")
    Draft202012Validator(TOOLS[name][1]).validate(arguments)


def tool_definitions():
    return [{"name": name, "description": description, "inputSchema": schema,
             "outputSchema": {"type": "object"}}
            for name, (description, schema) in TOOLS.items()]


def call_tool(name, arguments):
    validate_call(name, arguments)
    endpoint = urlsplit(os.getenv("COGNARA_MCP_BROKER_URL", "http://127.0.0.1:18770"))
    if (endpoint.scheme != "http" or endpoint.hostname not in {"127.0.0.1", "::1"}
            or not endpoint.port or endpoint.username is not None or endpoint.password is not None
            or endpoint.path not in {"", "/"} or endpoint.query or endpoint.fragment):
        raise ValueError("Invalid loopback broker URL")
    token = os.getenv("COGNARA_MCP_CLIENT_TOKEN", "").strip()
    token_file = os.getenv("COGNARA_MCP_CLIENT_TOKEN_FILE", "").strip()
    if token_file:
        with Path(token_file).open(encoding="ascii") as stream:
            if os.name == "posix" and os.fstat(stream.fileno()).st_mode & 0o077:
                raise ValueError("Broker token file must be private")
            token = stream.read(129).strip()
    if not token:
        raise ValueError("Broker authorization required")
    response = httpx.post(endpoint.geturl().rstrip("/") + "/call",
                          json={"name": name, "arguments": arguments},
                          headers={"Authorization": "Bearer " + token},
                          timeout=CLIENT_TIMEOUT, trust_env=False, follow_redirects=False)
    if response.status_code == 504:
        raise BusinessToolError("The upstream timed out; execution outcome is unknown. Do not automatically retry.")
    if response.status_code in (401, 403):
        raise BusinessToolError("The local grant expired or access was denied.")
    if response.status_code == 502:
        raise BusinessToolError("The upstream response was unavailable; a dispatched execution may still have run. Do not automatically retry.")
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("Invalid result")
    return result


def json_text(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def rpc_error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def handle_message(message, protocol=PROTOCOL, *, invoke=None):
    if (not isinstance(message, dict) or message.get("jsonrpc") != "2.0"
            or not isinstance(message.get("method"), str)):
        return rpc_error(None, -32600, "Invalid Request")
    method = message["method"]
    if "id" not in message:
        return None
    request_id = message["id"]
    if type(request_id) not in (str, int):
        return rpc_error(None, -32600, "Invalid Request")
    params = message.get("params", {})
    if not isinstance(params, dict):
        return rpc_error(request_id, -32602, "Invalid params")
    if method == "initialize":
        requested = params.get("protocolVersion")
        if not isinstance(requested, str):
            return rpc_error(request_id, -32602, "Invalid params")
        selected = requested if requested in PROTOCOLS else PROTOCOL
        result = {"protocolVersion": selected, "capabilities": {"tools": {}},
                  "serverInfo": {"name": SERVER_NAME, "version": "2.0.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_definitions()}
        if protocol < "2025-06-18":
            result["tools"] = [{key: value for key, value in tool.items() if key != "outputSchema"}
                               for tool in result["tools"]]
    elif method == "tools/call":
        try:
            data = (invoke or call_tool)(params.get("name"), params.get("arguments", {}))
            result = {"content": [{"type": "text", "text": json_text(data)}], "isError": False}
            if protocol >= "2025-06-18":
                result["structuredContent"] = data
        except httpx.TimeoutException:
            result = {"content": [{"type": "text", "text": "Timed out waiting for the broker; execution outcome is unknown. Do not automatically retry."}], "isError": True}
        except BusinessToolError as error:
            result = {"content": [{"type": "text", "text": str(error)}], "isError": True}
        except Exception:
            result = {"content": [{"type": "text", "text": ERROR}], "isError": True}
    else:
        return rpc_error(request_id, -32601, "Method not found")
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def strict_json(value):
    def pairs(items):
        out = {}
        for key, item in items:
            if key in out:
                raise ValueError("Duplicate JSON member")
            out[key] = item
        return out

    def reject(_):
        raise ValueError("Invalid JSON constant")

    return json.loads(value, object_pairs_hook=pairs, parse_constant=reject)


def main():
    protocol = PROTOCOL
    incoming = sys.stdin.buffer
    while line := incoming.readline(MAX_LINE + 1):
        try:
            if len(line) > MAX_LINE:
                while line and not line.endswith(b"\n"):
                    line = incoming.readline(MAX_LINE + 1)
                raise ValueError("Frame too large")
            message = strict_json(line.decode("utf-8"))
        except (ValueError, RecursionError):
            response = rpc_error(None, -32700, "Parse error")
        else:
            response = handle_message(message, protocol)
            if response and message.get("method") == "initialize" and "result" in response:
                protocol = response["result"]["protocolVersion"]
        if response is not None:
            sys.stdout.write(json_text(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
