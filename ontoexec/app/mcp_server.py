"""Minimal MCP stdio adapter for the D/E business evidence contract.

Run with ``python -m app.mcp_server``. This is a local/integration adapter: it
uses the configured local service identity and signing key to call the trusted
D/E boundary. A production deployment should replace it with the platform's
OAuth/identity provider and keep the same three tools.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from typing import Any

import httpx

PROTOCOL = "2024-11-05"
SERVER_NAME = "d-e-abc-business-gateway"


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def delegation_token() -> str:
    key = _env("COGNARA_SIGNING_KEY")
    if len(key) < 32:
        raise RuntimeError("COGNARA_SIGNING_KEY must be at least 32 bytes")
    claims = {
        "audience": "cognitive-business",
        "tenant_id": _env("COGNARA_TENANT_ID", "42"),
        "actor_user_id": _env("COGNARA_USER_ID", "demo-user"),
        "application_id": _env("COGNARA_APPLICATION_ID", "channel-replenishment-449"),
        "expires": int(time.time()) + 1800,
    }
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    unsigned = f"{header}.{body}"
    signature = _b64(hmac.new(key.encode(), unsigned.encode(), hashlib.sha256).digest())
    return f"{unsigned}.{signature}"


def _headers(purpose: str) -> dict[str, str]:
    token = _env("COGNARA_SERVICE_TOKEN")
    if not token:
        raise RuntimeError("COGNARA_SERVICE_TOKEN is required")
    return {
        "Authorization": "Bearer " + token,
        "X-Delegation-Token": delegation_token(),
        "X-Request-ID": "mcp_" + uuid.uuid4().hex,
        "X-Invocation-Purpose": purpose,
    }


def _request(method: str, path: str, *, purpose: str, payload: dict[str, Any] | None = None) -> Any:
    base = _env("DE_BASE_URL", "http://127.0.0.1:8034").rstrip("/")
    try:
        response = httpx.request(method, base + path, json=payload, headers=_headers(purpose),
                                 timeout=90, trust_env=False)
    except httpx.HTTPError as error:
        raise RuntimeError("D/E service unavailable") from error
    try:
        content = response.json()
    except ValueError as error:
        raise RuntimeError("D/E returned an invalid response") from error
    if response.status_code >= 400:
        message = content.get("error", {}).get("message") if isinstance(content, dict) else None
        raise RuntimeError(message or f"D/E returned HTTP {response.status_code}")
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
            "description": "通过受权 D/E 能力执行一次业务服务，返回业务结果、业务步骤、来源、口径与限制。",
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


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "list_business_capabilities":
        return _request("GET", "/e/v1/services", purpose="application_configuration")
    if name == "invoke_business_service":
        service_id = arguments.get("service_id")
        version = arguments.get("version")
        args = arguments.get("arguments")
        if not isinstance(service_id, str) or not service_id or not isinstance(version, str) or not version \
                or not isinstance(args, dict):
            raise ValueError("service_id, version and arguments are required")
        body = {
            "service_ref": {"service_id": service_id, "version": version},
            "channel": "INTERNAL_APPLICATION",
            "arguments": args,
            "correlation_context": {
                "turn_id": "mcp_" + uuid.uuid4().hex[:12],
                "application_release_id": "mcp_adapter",
                "assistant_message_id": "mcp_" + uuid.uuid4().hex[:12],
                "tool_call_id": "mcp_" + uuid.uuid4().hex[:12],
            },
        }
        result = _request("POST", "/internal/v1/service-executions", purpose="application_turn", payload=body)
        if isinstance(result, dict):
            result["business_evidence"] = _request(
                "GET", f"/internal/v1/executions/{result.get('step_executions', [{}])[-1].get('execution_id', '')}/evidence",
                purpose="evidence_read",
            ) if result.get("status") == "SUCCESS" and result.get("step_executions") else None
        return result
    if name == "get_execution_trace":
        execution_id = arguments.get("execution_id")
        if not isinstance(execution_id, str) or not execution_id:
            raise ValueError("execution_id is required")
        return _request("GET", f"/internal/v1/executions/{execution_id}/evidence",
                        purpose="evidence_read")
    raise ValueError(f"unknown tool: {name}")


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")
    if method == "notifications/initialized":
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
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "isError": False,
            }}
        except Exception as error:  # noqa: BLE001 MCP reports tool failures as content
            return {"jsonrpc": "2.0", "id": request_id, "result": {
                "content": [{"type": "text", "text": json.dumps({"error": str(error)}, ensure_ascii=False)}],
                "isError": True,
            }}
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
            response = handle_message(message)
        except (ValueError, TypeError, RuntimeError) as error:
            response = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": str(error)}}
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
