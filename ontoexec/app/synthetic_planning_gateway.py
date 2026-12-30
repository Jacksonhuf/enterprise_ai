"""Isolated HTTP adapter exposing synthetic planning through the E-facing contract.

This is test infrastructure, not a production identity or business-data gateway.
It binds ephemeral operator-issued tokens for one loopback server and never
writes business databases. Every result and evidence payload carries a marker.
"""

from collections import OrderedDict
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
from threading import RLock

from .fg_json_store import loads_json
from .synthetic_planning import run_case


MARKER = "SYNTHETIC_LOCAL_TEST_ONLY"
VERSION = "test-1"
SERVICES = {
    "synthetic-planning-q13": "q13",
    "synthetic-planning-atp": "atp",
    "synthetic-planning-work-center": "work-center",
}
LIMIT = 32_768


class _Gateway:
    def __init__(self, service_token, delegations):
        self._service = service_token
        self._delegations = dict(delegations)
        self._lock = RLock()
        self._responses = OrderedDict()
        self._evidence = OrderedDict()

    def valid(self, headers, purpose):
        return (headers.get("Authorization") == "Bearer " + self._service
                and headers.get("X-Invocation-Purpose") == purpose
                and headers.get("X-Delegation-Token") == self._delegations.get(purpose)
                and isinstance(headers.get("X-Request-ID"), str)
                and bool(re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", headers["X-Request-ID"])))

    def discovery(self):
        return {"items": [
            {"service_id": service_id, "service_version": VERSION,
             "name": f"Synthetic local acceptance case: {case}", "service_kind": "SCENARIO",
             "channel": "INTERNAL_APPLICATION", "provenance": MARKER,
             "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
             "output_schema": {"type": "object"}, "contract_revision": "synthetic-test-1"}
            for service_id, case in SERVICES.items()], "next_cursor": None}

    def invoke(self, headers, body):
        if not isinstance(body, dict):
            raise ValueError
        service_id = body.get("service_ref", {}).get("service_id")
        version = body.get("service_ref", {}).get("version")
        arguments = body.get("arguments", {})
        if (body.get("channel") != "INTERNAL_APPLICATION" or version != VERSION
                or service_id not in SERVICES or type(arguments) is not dict or arguments):
            raise ValueError
        idem = headers.get("Idempotency-Key", "")
        digest = sha256(json.dumps([service_id, version, arguments], sort_keys=True).encode()).hexdigest()
        with self._lock:
            if idem:
                prior = self._responses.get(idem)
                if prior:
                    if prior[0] != digest:
                        raise PermissionError("IDEMPOTENCY_CONFLICT")
                    return prior[1]
            result = run_case(SERVICES[service_id])
            eid = "synthetic_" + sha256((idem + digest).encode()).hexdigest()[:32] if idem else "synthetic_" + secrets.token_hex(16)
            answer_digest = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
            evidence = {
                "contract": "de.business-evidence/1.0", "execution_id": eid, "status": "SUCCESS",
                "provenance": MARKER, "answer": result,
                "flow": [{"order": 1, "business_step": "Synthetic local acceptance", "what": "Run deterministic in-memory fixture",
                          "why": "Exercise MCP and service boundaries without changing business data", "result": MARKER}],
                "basis": {"limits": [MARKER + ": fabricated values for interface tests; not real inventory, costs, or labor."]},
                "verification": {"result_digest": "sha256:" + answer_digest},
            }
            response = {"status": "SUCCESS", "service_execution_id": eid, "result": result,
                        "step_executions": [{"execution_id": eid, "status": "SUCCESS"}]}
            if idem:
                self._responses[idem] = (digest, response)
            self._evidence[eid] = {"execution_id": eid, "status": "SUCCESS", "business_evidence": evidence}
            while len(self._evidence) > 128:
                self._evidence.popitem(last=False)
            while len(self._responses) > 128:
                self._responses.popitem(last=False)
            return response

    def trace(self, execution_id):
        with self._lock:
            return self._evidence.get(execution_id)


def make_server(service_token, delegations, *, port=0):
    """Return a loopback server using only explicitly supplied test credentials."""
    gateway = _Gateway(service_token, delegations)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, *_):
            pass

        def reply(self, status, value):
            raw = json.dumps(value, sort_keys=True).encode("ascii")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            headers = self.headers
            if (self.path not in {"/internal/v1/services/discover", "/internal/v1/service-executions"}
                    or not gateway.valid(headers, "application_turn")):
                return self.reply(403, {"error": {"code": "SCOPE_DENIED"}})
            size = headers.get_all("Content-Length", [])
            if len(size) != 1 or not re.fullmatch(r"[1-9][0-9]{0,5}", size[0]) or int(size[0]) > LIMIT:
                return self.reply(400, {"error": {"code": "INVALID_REQUEST"}})
            try:
                body = loads_json(self.rfile.read(int(size[0])))
                if self.path == "/internal/v1/services/discover":
                    if body != {"channel": "INTERNAL_APPLICATION"}:
                        raise ValueError
                    return self.reply(200, gateway.discovery())
                return self.reply(200, gateway.invoke(headers, body))
            except PermissionError:
                return self.reply(409, {"error": {"code": "IDEMPOTENCY_CONFLICT"}})
            except (ValueError, TypeError):
                return self.reply(400, {"error": {"code": "INVALID_REQUEST"}})
            except Exception:
                return self.reply(503, {"error": {"code": "CAPABILITY_UNAVAILABLE"}})

        def do_GET(self):
            if not gateway.valid(self.headers, "evidence_read"):
                return self.reply(403, {"error": {"code": "SCOPE_DENIED"}})
            parts = self.path.split("/")
            if len(parts) != 6 or parts[1:4] != ["internal", "v1", "executions"] or parts[5] != "evidence":
                return self.reply(404, {})
            evidence = gateway.trace(parts[4])
            return self.reply(200, evidence) if evidence else self.reply(403, {"error": {"code": "SCOPE_DENIED"}})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
