"""Operator-owned, loopback-only bridge for the standalone business MCP."""
from __future__ import annotations

import hmac
import os
import re
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .mcp_server import MAX_LINE, TOOLS, json_text, strict_json, validate_call
from .mcp_query_catalog import active_query_catalog


PURPOSES = {
    "list_business_capabilities": "application_turn",
    "invoke_business_service": "application_turn",
    "get_execution_trace": "evidence_read",
    "discover_business_assets": "application_configuration",
    "get_asset_context": "application_configuration",
    "describe_relational_queries": "application_configuration",
    "query_relational_facts": "application_turn",
    "query_graph_facts": "application_turn",
}
UPSTREAM_TIMEOUT = 150


def upstream_url(value):
    url = urlsplit(value)
    if (not url.hostname or url.username is not None or url.password is not None
            or url.path not in {"", "/"} or url.query or url.fragment
            or (url.scheme != "https" and not (
                 url.scheme == "http" and url.hostname in {"127.0.0.1", "::1"}))):
        raise ValueError("Invalid upstream URL")
    return url.geturl().rstrip("/")


class Broker:
    def __init__(self, config):
        self.de_url = upstream_url(config["de_url"])
        self.abc_url = upstream_url(config["abc_url"])
        self.service_token = config["service_token"]
        self.client_token = config["client_token"]
        self.expires_at = config["expires_at"]
        self.release_id = config.get("release_id")
        self.turn_id = config.get("turn_id")
        self.delegations = config["delegations"]
        self.query_catalog = config.get("query_catalog", {})
        self.service_refs = config.get("service_refs")
        self.tools = frozenset(config["tools"])
        if (not isinstance(self.client_token, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", self.client_token)
                or not isinstance(self.service_token, str) or not self.service_token
                or self.client_token == self.service_token
                or self.client_token in self.delegations.values()
                or type(self.expires_at) is not int or not time.time() < self.expires_at <= time.time() + 3600
                or not self.tools or not self.tools <= TOOLS.keys()
                or any(not self.delegations.get(PURPOSES[name]) for name in self.tools)
                or ("invoke_business_service" in self.tools and not (self.release_id and self.turn_id))):
            raise ValueError("Invalid or expired broker configuration")

    def authorized(self, header):
        return (time.time() < self.expires_at and isinstance(header, str) and header.isascii()
                and hmac.compare_digest(header, "Bearer " + self.client_token))

    def _request(self, base, method, path, name, *, payload=None, params=None, key=None):
        purpose = PURPOSES[name]
        headers = {"Authorization": "Bearer " + self.service_token,
                   "X-Delegation-Token": self.delegations[purpose],
                   "X-Request-ID": "mcp_" + uuid.uuid4().hex,
                   "X-Invocation-Purpose": purpose}
        if key:
            headers["Idempotency-Key"] = key
        response = httpx.request(method, base + path, json=payload, params=params, headers=headers,
                                 timeout=UPSTREAM_TIMEOUT, trust_env=False, follow_redirects=False)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid upstream response")
        return data

    def call(self, name, args):
        validate_call(name, args)
        if name not in self.tools or time.time() >= self.expires_at:
            raise PermissionError("Tool unavailable for this grant")
        if name == "list_business_capabilities":
            data = self._request(self.de_url, "POST", "/internal/v1/services/discover", name,
                                 payload={"channel": "INTERNAL_APPLICATION"})
            if self.service_refs is not None:
                data["items"] = [row for row in data["items"] if
                                 {"service_id": row["service_id"], "version": row["service_version"]} in self.service_refs]
            return data
        if name == "invoke_business_service":
            if self.service_refs is not None and {k: args[k] for k in ("service_id", "version")} not in self.service_refs:
                raise PermissionError("Service version is not referenced by this release")
            call_id = "mcp_" + uuid.uuid4().hex
            body = {"service_ref": {"service_id": args["service_id"], "version": args["version"]},
                    "channel": "INTERNAL_APPLICATION", "arguments": args["arguments"],
                    "correlation_context": {"turn_id": self.turn_id, "application_release_id": self.release_id,
                                            "assistant_message_id": "mcp_" + uuid.uuid4().hex[:12],
                                            "tool_call_id": call_id}}
            data = self._request(self.de_url, "POST", "/internal/v1/service-executions", name,
                                 payload=body, key=call_id)
            return {"status": data["status"], "service_execution_id": data["service_execution_id"],
                    "result": data.get("result"),
                    "partial_reason": data.get("partial_reason"),
                    "error": data.get("error"),
                    "execution_ids": [step["execution_id"] for step in data.get("step_executions") or []]}
        if name == "get_execution_trace":
            execution_id = args["execution_id"]
            data = self._request(self.de_url, "GET", f"/internal/v1/executions/{execution_id}/evidence", name)
            evidence = data.get("business_evidence")
            if (not isinstance(evidence, dict) or evidence.get("contract") != "de.business-evidence/1.0"
                    or data.get("execution_id") != execution_id or evidence.get("execution_id") != execution_id
                    or not isinstance(data.get("status"), str) or data["status"] != evidence.get("status")):
                raise ValueError("Matching business evidence unavailable")
            return evidence
        if name == "discover_business_assets":
            params = {"limit": 10, **args, "view": "CONSUMER", "include_related": "false"}
            return self._request(self.abc_url, "GET", "/api/a4/assets", name, params=params)
        if name in {"get_asset_context", "describe_relational_queries"}:
            level = "EXECUTION_CONTEXT" if name == "describe_relational_queries" else args.get("level", "SUMMARY")
            params = {"level": level, "view": "CONSUMER", **args.get("exact", {})}
            context = self._request(self.abc_url, "GET", f"/api/a4/assets/{args['asset_id']}/context", name,
                                    params=params)
            if level == "EXECUTION_CONTEXT":
                hints = active_query_catalog(context, self.query_catalog)
                if name == "describe_relational_queries":
                    return {"asset_id": args["asset_id"], "status": "AVAILABLE" if hints else "UNAVAILABLE",
                            "relational_query_catalog": hints}
                if hints is not None:
                    context["relational_query_catalog"] = hints
            return context
        if name == "query_relational_facts":
            return self._request(self.abc_url, "POST", "/c2/v1/semantic-query", name,
                                 payload={"query_ir": {**args, "call_id": "mcp_" + uuid.uuid4().hex}})
        if name == "query_graph_facts":
            return self._request(self.abc_url, "POST", "/c1/v1/graph-query", name, payload=args)
        raise ValueError("Unknown tool")


def serve(broker, port=18770):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, *_):
            pass

        def respond(self, status, value):
            raw = json_text(value).encode("ascii")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            if self.path != "/call":
                return self.respond(404, {})
            headers = self.headers.get_all("Authorization", [])
            if len(headers) != 1 or not broker.authorized(headers[0]):
                return self.respond(401, {})
            size = self.headers.get_all("Content-Length", [])
            if (self.headers.get("Transfer-Encoding") or len(size) != 1
                    or not re.fullmatch(r"[1-9][0-9]{0,6}", size[0]) or int(size[0]) > MAX_LINE
                    or self.headers.get_content_type() != "application/json"):
                return self.respond(400, {})
            try:
                message = strict_json(self.rfile.read(int(size[0])).decode("utf-8"))
                if not isinstance(message, dict) or message.keys() != {"name", "arguments"}:
                    return self.respond(400, {})
                result = broker.call(message["name"], message["arguments"])
                json_text(result)
            except httpx.TimeoutException:
                return self.respond(504, {})
            except httpx.HTTPStatusError as error:
                status = error.response.status_code
                return self.respond(status if status in (400, 401, 403, 504) else 502, {})
            except httpx.HTTPError:
                return self.respond(502, {})
            except PermissionError:
                return self.respond(403, {})
            except Exception:
                return self.respond(400, {})
            self.respond(200, result)

    return HTTPServer(("127.0.0.1", port), Handler)


def main():
    try:
        config = strict_json(Path(os.environ["COGNARA_MCP_BROKER_CONFIG"]).read_text(encoding="utf-8"))
        broker = Broker(config)
        with serve(broker, config.get("port", 18770)) as server:
            # Expired local grants stop accepting connections as well as rejecting every call.
            server.timeout = 1
            while time.time() < broker.expires_at:
                server.handle_request()
    except (OSError, KeyError, ValueError, TypeError):
        raise SystemExit("Unable to start the local business broker") from None


if __name__ == "__main__":
    main()
