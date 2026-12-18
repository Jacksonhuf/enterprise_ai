"""Minimal MCP stdio adapter for the D/E business evidence contract.

Run with ``python -m app.mcp_server``. This is a local/integration adapter: it
uses a platform-issued delegation supplied by its trusted launcher. This
adapter must not be distributed with shared service credentials.
"""
from __future__ import annotations

import os
import re
import sys
import uuid
from typing import Any

import httpx

from .fg_json_store import dumps_json, loads_json

PROTOCOL = "2024-11-05"
SERVER_NAME = "d-e-abc-business-gateway"


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _headers(purpose: str) -> dict[str, str]:
    token = _env("COGNARA_SERVICE_TOKEN")
    delegation = _env(f"COGNARA_MCP_DELEGATION_{purpose.upper()}")
    if not token or not delegation:
        raise RuntimeError("Trusted service credential and purpose-bound delegation are required")
    return {
        "Authorization": "Bearer " + token,
        "X-Delegation-Token": delegation,
        "X-Request-ID": "mcp_" + uuid.uuid4().hex,
        "X-Invocation-Purpose": purpose,
    }


def _request(method: str, path: str, *, purpose: str, payload: dict[str, Any] | None = None,
             key: str | None = None) -> Any:
    base = _env("DE_BASE_URL", "http://127.0.0.1:8034").rstrip("/")
    try:
        headers = _headers(purpose)
        if key:
            headers["Idempotency-Key"] = key
        response = httpx.request(method, base + path, json=payload, headers=headers,
                                 timeout=90, trust_env=False)
    except httpx.HTTPError as error:
        raise RuntimeError("D/E service unavailable") from error
    try:
        content = response.json()
    except ValueError as error:
        raise RuntimeError("D/E returned an invalid response") from error
    if not response.is_success:
        raise RuntimeError(f"D/E returned HTTP {response.status_code}")
    return content


def tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "name": "list_business_capabilities",
            "description": "列出已发布的业务能力及其业务参数。",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        {
            "name": "invoke_business_service",
            "description": "执行受权业务服务，返回状态和执行标识；用 get_execution_trace 查询对应的业务结果与依据。",
            "inputSchema": {
                "type": "object",
                "required": ["service_id", "version", "arguments"],
                "additionalProperties": False,
                "properties": {
                    "service_id": {"type": "string", "minLength": 1},
                    "version": {"type": "string", "minLength": 1},
                    "arguments": {"type": "object"},
                },
            },
        },
        {
            "name": "get_execution_trace",
            "description": "按 execution_id 读取同一执行的结构化业务证据与流程。",
            "inputSchema": {
                "type": "object",
                "required": ["execution_id"],
                "additionalProperties": False,
                "properties": {"execution_id": {"type": "string", "minLength": 1}},
            },
        },
    ]


def _business_evidence(execution_id: str) -> dict[str, Any]:
    if not isinstance(execution_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", execution_id):
        raise ValueError("Invalid execution_id")
    data = _request("GET", f"/internal/v1/executions/{execution_id}/evidence", purpose="evidence_read")
    evidence = data.get("business_evidence") if isinstance(data, dict) else None
    if (not isinstance(evidence, dict) or evidence.get("contract") != "de.business-evidence/1.0"
            or data.get("execution_id") != execution_id or evidence.get("execution_id") != execution_id
            or data.get("status") != evidence.get("status")):
        raise RuntimeError("Matching business evidence is unavailable")
    return evidence


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "list_business_capabilities":
        return _request("POST", "/internal/v1/services/discover", purpose="application_configuration",
                        payload={"channel": "INTERNAL_APPLICATION"})
    if name == "invoke_business_service":
        service_id = arguments.get("service_id")
        version = arguments.get("version")
        args = arguments.get("arguments")
        if not isinstance(service_id, str) or not service_id or not isinstance(version, str) or not version \
                or not isinstance(args, dict):
            raise ValueError("service_id, version and arguments are required")
        turn_id = _env("COGNARA_MCP_TURN_ID")
        release_id = _env("COGNARA_MCP_RELEASE_ID")
        if not turn_id or not release_id:
            raise RuntimeError("Trusted launcher must supply the delegated turn and release")
        tool_call_id = "mcp_" + uuid.uuid4().hex
        body = {
            "service_ref": {"service_id": service_id, "version": version},
            "channel": "INTERNAL_APPLICATION",
            "arguments": args,
            "correlation_context": {
                "turn_id": turn_id,
                "application_release_id": release_id,
                "assistant_message_id": "mcp_" + uuid.uuid4().hex[:12],
                "tool_call_id": tool_call_id,
            },
        }
        result = _request("POST", "/internal/v1/service-executions", purpose="application_turn",
                          payload=body, key=tool_call_id)
        steps = result.get("step_executions") or []
        return {"status": result["status"], "service_execution_id": result["service_execution_id"],
                "execution_ids": [step["execution_id"] for step in steps]}
    if name == "get_execution_trace":
        return _business_evidence(arguments.get("execution_id"))
    raise ValueError(f"unknown tool: {name}")


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")
    if "id" not in message:
        return None
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": "1.0.0"},
        }}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": tool_definitions()}}
    if method == "tools/call":
        params = message.get("params") or {}
        try:
            result = call_tool(str(params.get("name") or ""), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": request_id, "result": {
                "content": [{"type": "text", "text": dumps_json(result)}],
                "isError": False,
            }}
        except Exception:  # noqa: BLE001 Do not return downstream diagnostics.
            return {"jsonrpc": "2.0", "id": request_id, "result": {
                "content": [{"type": "text", "text": "业务服务未完成请求或证据不可用。"}],
                "isError": True,
            }}
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = loads_json(line)
            if not isinstance(message, dict):
                raise ValueError("MCP request must be an object")
            response = handle_message(message)
        except (ValueError, TypeError, RuntimeError):
            response = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "Invalid request"}}
        if response is not None:
            sys.stdout.write(dumps_json(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
