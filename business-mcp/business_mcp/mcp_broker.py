"""Operator-owned, loopback-only bridge for the standalone business MCP."""
from __future__ import annotations

import hmac
import os
import re
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Thread
from urllib.parse import urlsplit

import httpx

from . import mcp_context_bundle as bundle
from .mcp_jobs import ExecutionJobs
from .mcp_server import (
    ASYNC_SERVICE_TOOLS, BusinessToolError, GRAPH_TOOLS, MAX_LINE, TOOLS,
    UNKNOWN_SERVICE_TOOLS, json_text, strict_json, validate_arguments,
)
from .mcp_query_catalog import active_query_catalog


PURPOSES = {
    "list_business_capabilities": "application_turn",
    "invoke_business_service": "application_turn",
    "submit_service_execution": "application_turn",
    "get_service_execution_status": "application_turn",
    "get_execution_trace": "evidence_read",
    "discover_business_assets": "application_configuration",
    "get_asset_context": "application_configuration",
    bundle.TOOL: "application_turn",
    "describe_relational_queries": "application_configuration",
    "query_relational_facts": "application_turn",
    "describe_graph_queries": "application_turn",
    "query_graph_facts": "application_turn",
}
UPSTREAM_TIMEOUT = 150
MAX_GRAPH_DISCOVERY_ASSETS = 8
MAX_LOCAL_HANDLERS = 4


def upstream_error(response, name):
    status = response.status_code
    code = {400: "INVALID_ARGUMENTS", 422: "INVALID_ARGUMENTS",
            401: "SCOPE_DENIED", 403: "SCOPE_DENIED", 404: "SCOPE_DENIED",
             504: "TIMEOUT_UNKNOWN"}.get(status, "BAD_UPSTREAM_RESPONSE")
    if name == bundle.TOOL:
        code = {413: "CONTEXT_BUNDLE_LIMIT", 504: "CONTEXT_READ_TIMEOUT"}.get(status, code)
    # A bare 429 could come from an intermediary. Trust only C1's exact
    # status/code pair, never its accompanying body fields or denial bodies.
    if status == 429 and name in GRAPH_TOOLS and len(response.content) <= 4096:
        try:
            if strict_json(response.text)["error"]["code"] == "GRAPH_LIMIT":
                code = "GRAPH_LIMIT"
        except (KeyError, TypeError, ValueError, RecursionError):
            pass
    error = BusinessToolError(code, unknown_outcome=name == "invoke_business_service")
    error.upstream_status = status  # Internal only, for optional discovery probes.
    return error


def project_service_execution(data):
    status = data["status"]
    execution_id = data["service_execution_id"]
    steps = data.get("step_executions")
    if (status not in ("SUCCESS", "EMPTY", "PARTIAL", "FAILED")
            or not isinstance(execution_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", execution_id)
            or (steps is not None and not isinstance(steps, list))):
        raise ValueError
    step_ids = [step["execution_id"] for step in (steps or [])]
    if any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value)
           for value in step_ids):
        raise ValueError
    if status == "FAILED":
        # This is a structured terminal outcome, unlike a lost response.
        # Do not forward arbitrary upstream diagnostics, even from a 2xx body.
        raise BusinessToolError("EXECUTION_FAILED")
    partial = BusinessToolError("PARTIAL_RESULT").payload()["error"] if status == "PARTIAL" else None
    return {"status": status, "service_execution_id": execution_id,
            "result": data.get("result"), "partial_reason": partial["message"] if partial else None,
             "error": partial, "execution_ids": step_ids}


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
        graph_assets = config.get("graph_asset_ids")
        if graph_assets is not None and (
                not isinstance(graph_assets, (list, tuple, set, frozenset))
                or any(type(asset) is not str or re.fullmatch(r"[0-9a-f]{32}", asset) is None
                       for asset in graph_assets)):
            raise ValueError("Invalid graph asset allowlist")
        self.graph_asset_ids = None if graph_assets is None else frozenset(graph_assets)
        self.tools = frozenset(config["tools"])
        if (not isinstance(self.client_token, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", self.client_token)
                or not isinstance(self.service_token, str) or not self.service_token
                or self.client_token == self.service_token
                or self.client_token in self.delegations.values()
                or type(self.expires_at) is not int or not time.time() < self.expires_at <= time.time() + 3600
                or not self.tools or not self.tools <= TOOLS.keys()
                or any(not self.delegations.get(PURPOSES[name]) for name in self.tools)
                or (self.tools & UNKNOWN_SERVICE_TOOLS and not (self.release_id and self.turn_id))):
            raise ValueError("Invalid or expired broker configuration")
        self._jobs = ExecutionJobs(self._invoke_async, self._require_live_grant) if self.tools & ASYNC_SERVICE_TOOLS else None

    def authorized(self, header):
        return time.time() < self.expires_at and self.matches_token(header)

    def matches_token(self, header):
        return (isinstance(header, str) and header.isascii()
                and hmac.compare_digest(header, "Bearer " + self.client_token))

    def _request(self, base, method, path, name, *, payload=None, params=None, key=None):
        purpose = PURPOSES[name]
        headers = {"Authorization": "Bearer " + self.service_token,
                   "X-Delegation-Token": self.delegations[purpose],
                   "X-Request-ID": "mcp_" + uuid.uuid4().hex,
                   "X-Invocation-Purpose": purpose}
        if key:
            headers["Idempotency-Key"] = key
        try:
            if name == bundle.TOOL:
                return self._request_context_bundle(base + path, payload, headers)
            response = httpx.request(method, base + path, json=payload, params=params, headers=headers,
                                     timeout=10 if name == "describe_graph_queries" else UPSTREAM_TIMEOUT,
                                     trust_env=False, follow_redirects=False)
        except httpx.TimeoutException:
            raise BusinessToolError("CONTEXT_READ_TIMEOUT" if name == bundle.TOOL else "TIMEOUT_UNKNOWN") from None
        except httpx.HTTPError:
            raise BusinessToolError("BAD_UPSTREAM_RESPONSE", unknown_outcome=name == "invoke_business_service") from None
        if not response.is_success:
            raise upstream_error(response, name)
        data = strict_json(response.text)
        if not isinstance(data, dict) or (name != "invoke_business_service" and data.get("error") is not None):
            raise ValueError
        return data

    def _request_context_bundle(self, url, payload, headers):
        budget = payload.get("budget", {})
        max_bytes = budget.get("response_bytes", bundle.MAX_RESPONSE_BYTES)
        timeout = budget.get("seconds", bundle.DEFAULT_SECONDS) + 5
        deadline = time.monotonic() + timeout
        with httpx.stream("POST", url, json=payload, headers={**headers, "Accept-Encoding": "identity"},
                          timeout=timeout,
                          trust_env=False, follow_redirects=False) as response:
            if response.status_code != 200:
                raise upstream_error(response, bundle.TOOL)
            if response.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ValueError("Context bundle is not JSON")
            if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
                raise ValueError("Unexpected context bundle transfer encoding")
            body = bytearray()
            for part in response.iter_bytes():
                if time.monotonic() >= deadline:
                    raise BusinessToolError("CONTEXT_READ_TIMEOUT")
                if len(body) + len(part) > max_bytes:
                    raise ValueError("Context bundle response exceeds its byte limit")
                body.extend(part)
            return strict_json(body.decode("utf-8"))

    def _require_live_grant(self, *, checking_job=False):
        if time.time() >= self.expires_at:
            raise BusinessToolError("GRANT_EXPIRED", unknown_outcome=checking_job)

    def _check_service(self, args):
        if self.service_refs is not None and {k: args[k] for k in ("service_id", "version")} not in self.service_refs:
            raise BusinessToolError("SCOPE_DENIED")

    def _invoke_async(self, args):
        # The queue already enforced explicit submit/poll scope. The worker
        # rechecks expiry, arguments, and the release's service allowlist.
        self._require_live_grant()
        validate_arguments("invoke_business_service", args)
        return self._checked_call("invoke_business_service", args)

    def call(self, name, args):
        self._require_live_grant(checking_job=name == "get_service_execution_status")
        validate_arguments(name, args)
        if name not in self.tools:
            raise BusinessToolError("SCOPE_DENIED")
        return self._checked_call(name, args)

    def _checked_call(self, name, args):
        try:
            result = self._call(name, args)
            if not isinstance(result, dict):
                raise ValueError
            json_text(result)
            return result
        except BusinessToolError:
            raise
        except Exception:
            raise BusinessToolError("BAD_UPSTREAM_RESPONSE", unknown_outcome=name in UNKNOWN_SERVICE_TOOLS) from None

    def _call(self, name, args):
        if name == "list_business_capabilities":
            data = self._request(self.de_url, "POST", "/internal/v1/services/discover", name,
                                 payload={"channel": "INTERNAL_APPLICATION", **args})
            if self.service_refs is not None:
                data["items"] = [row for row in data["items"] if
                                 {"service_id": row["service_id"], "version": row["service_version"]} in self.service_refs]
            return data
        if name == bundle.TOOL:
            data = self._request(self.abc_url, "POST", "/api/a4/context-bundle", name,
                                 payload={**args, "view": "CONSUMER"})
            bundle.validate_output(data, args)
            return data
        if name == "submit_service_execution":
            invoke_args = {k: args[k] for k in ("service_id", "version", "arguments")}
            self._check_service(invoke_args)
            return self._jobs.submit(args["request_key"], invoke_args)
        if name == "get_service_execution_status":
            return self._jobs.status(args["execution_handle"])
        if name == "invoke_business_service":
            self._check_service(args)
            call_id = "mcp_" + uuid.uuid4().hex
            body = {"service_ref": {"service_id": args["service_id"], "version": args["version"]},
                    "channel": "INTERNAL_APPLICATION", "arguments": args["arguments"],
                    "correlation_context": {"turn_id": self.turn_id, "application_release_id": self.release_id,
                                            "assistant_message_id": "mcp_" + uuid.uuid4().hex[:12],
                                            "tool_call_id": call_id}}
            self._require_live_grant()
            data = self._request(self.de_url, "POST", "/internal/v1/service-executions", name,
                                 payload=body, key=call_id)
            return project_service_execution(data)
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
            data = self._request(self.abc_url, "GET", "/api/a4/assets", name, params=params)
            return {**data, "query_navigation": self._query_navigation()}
        if name in {"get_asset_context", "describe_relational_queries"}:
            level = "EXECUTION_CONTEXT" if name == "describe_relational_queries" else args.get("level", "SUMMARY")
            params = {"level": level, "view": "CONSUMER", **args.get("exact", {})}
            context = self._request(self.abc_url, "GET", f"/api/a4/assets/{args['asset_id']}/context", name,
                                    params=params)
            if level == "EXECUTION_CONTEXT":
                hints = active_query_catalog(context, self.query_catalog)
                if name == "describe_relational_queries":
                    return {"asset_id": args["asset_id"], "status": "AVAILABLE" if hints else "UNAVAILABLE",
                            "relational_query_catalog": hints,
                            "query_navigation": self._query_navigation()}
                if hints is not None:
                    context["relational_query_catalog"] = hints
                context["query_navigation"] = self._query_navigation()
            return context
        if name == "query_relational_facts":
            return self._request(self.abc_url, "POST", "/c2/v1/semantic-query", name,
                                 payload={"query_ir": {**args, "call_id": "mcp_" + uuid.uuid4().hex}})
        if name == "describe_graph_queries":
            return self._describe_graph(args.get("asset_id"))
        if name == "query_graph_facts":
            self._check_graph_asset(args["asset_id"])
            return self._request(self.abc_url, "POST", "/c1/v1/graph-query", name, payload=args)
        raise ValueError("Unknown tool")

    def _query_navigation(self):
        routes = []
        if "describe_relational_queries" in self.tools:
            routes.append({"kind": "RELATIONAL", "tool": "describe_relational_queries", "use": "Tabular facts"})
        if "describe_graph_queries" in self.tools:
            route = {"kind": "GRAPH", "tool": "describe_graph_queries", "use": "Linked entities and relationships"}
            if self.graph_asset_ids is not None and len(self.graph_asset_ids) <= MAX_GRAPH_DISCOVERY_ASSETS:
                route["arguments"] = {}
            routes.append(route)
        return {"routes": routes, "note": "These are discovery routes, not proof of data availability. "
                "No match here does not rule out another backend. For relationships, check the graph route before concluding absence."}

    def _check_graph_asset(self, asset_id):
        if self.graph_asset_ids is not None and asset_id not in self.graph_asset_ids:
            raise BusinessToolError("SCOPE_DENIED")

    def _describe_graph(self, asset_id):
        def describe(candidate):
            data = self._request(self.abc_url, "POST", "/c1/v1/graph-capabilities",
                                 "describe_graph_queries", payload={"asset_id": candidate})
            if data.get("asset_id") != candidate or data.get("status") not in ("AVAILABLE", "UNAVAILABLE"):
                raise ValueError("Invalid C1 graph capabilities response")
            return data

        if asset_id is not None:
            self._check_graph_asset(asset_id)
            return describe(asset_id)
        if self.graph_asset_ids is None or len(self.graph_asset_ids) > MAX_GRAPH_DISCOVERY_ASSETS:
            # Never fall back to an unrestricted catalog scan or a partial result.
            raise BusinessToolError("INVALID_ARGUMENTS")
        items = []
        for candidate in sorted(self.graph_asset_ids):
            if time.time() >= self.expires_at:
                raise BusinessToolError("GRANT_EXPIRED")
            try:
                data = describe(candidate)
            except BusinessToolError as exc:
                if exc.code != "SCOPE_DENIED" or getattr(exc, "upstream_status", None) != 403:
                    raise
                continue
            if data["status"] == "AVAILABLE":
                items.append(data)
        if time.time() >= self.expires_at:
            raise BusinessToolError("GRANT_EXPIRED")
        return {"items": items}


class _BoundedLocalServer(HTTPServer):
    """Keep a blocked synchronous call from monopolizing the loopback listener."""

    def __init__(self, *args):
        self._slots = BoundedSemaphore(MAX_LOCAL_HANDLERS)
        super().__init__(*args)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            # Do not buffer unlimited connections or start an unbounded thread.
            self.shutdown_request(request)
            return
        try:
            # As before, accepted synchronous requests can finish after the
            # expired grant has closed the listener to new requests.
            Thread(target=self._handle_connection, args=(request, client_address), daemon=False).start()
        except RuntimeError:
            self._slots.release()
            self.shutdown_request(request)

    def _handle_connection(self, request, client_address):
        try:
            self.finish_request(request, client_address)
        except Exception:
            # Never print request/exception details, even on disconnect.
            pass
        finally:
            try:
                self.shutdown_request(request)
            finally:
                self._slots.release()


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
            if len(headers) != 1 or not broker.matches_token(headers[0]):
                return self.respond(401, BusinessToolError("SCOPE_DENIED").payload())
            if time.time() >= broker.expires_at:
                return self.respond_error(BusinessToolError("GRANT_EXPIRED"))
            size = self.headers.get_all("Content-Length", [])
            if (self.headers.get("Transfer-Encoding") or len(size) != 1
                    or not re.fullmatch(r"[1-9][0-9]{0,6}", size[0]) or int(size[0]) > MAX_LINE
                    or self.headers.get_content_type() != "application/json"):
                return self.respond_error(BusinessToolError("INVALID_ARGUMENTS"))
            try:
                message = strict_json(self.rfile.read(int(size[0])).decode("utf-8"))
                if not isinstance(message, dict) or message.keys() != {"name", "arguments"}:
                    raise ValueError
            except (ValueError, RecursionError, OSError):
                return self.respond_error(BusinessToolError("INVALID_ARGUMENTS"))
            try:
                result = broker.call(message["name"], message["arguments"])
            except BusinessToolError as error:
                return self.respond_error(error)
            self.respond(200, result)

        def respond_error(self, error):
            return self.respond(error.status, error.payload())

    return _BoundedLocalServer(("127.0.0.1", port), Handler)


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
