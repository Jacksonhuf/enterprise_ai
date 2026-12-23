"""Run three synthetic cases through the real stdio client and broker.

The upstream is a test-only HTTP adapter, not the deployed E or C2 API.
It uses ephemeral loopback ports, in-memory evidence and disposable credentials.
"""

from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Thread
import time


ROOT = Path(__file__).resolve().parents[2]
MCP = ROOT / "business-mcp"
sys.path[:0] = [str(ROOT / "ontoexec"), str(MCP), str(MCP / "tools")]

from app.synthetic_planning import run_case
from business_mcp.mcp_broker import Broker, PURPOSES, serve
from smoke_shared_demo import envelopes


MARKER = "SYNTHETIC_LOCAL_TEST_ONLY"
SERVICE = "synthetic-planning-test"
CASES = ("q13", "atp", "work-center")


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def adapter(token, delegations):
    traces = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, data):
            raw = json.dumps(data, sort_keys=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def scoped(self, purpose):
            return (self.headers.get("Authorization") == "Bearer " + token
                    and self.headers.get("X-Invocation-Purpose") == purpose
                    and self.headers.get("X-Delegation-Token") == delegations[purpose])

        def do_POST(self):
            if not self.scoped("application_turn"):
                return self.reply(403, {})
            if self.path == "/internal/v1/services/discover":
                return self.reply(200, {"items": [{"service_id": SERVICE, "service_version": "test-1",
                    "name": "Synthetic planning fixtures only", "provenance": MARKER}], "next_cursor": None})
            if self.path != "/internal/v1/service-executions":
                return self.reply(404, {})
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 32768:
                return self.reply(400, {})
            body = json.loads(self.rfile.read(size))
            args = body.get("arguments", {})
            if (body.get("service_ref") != {"service_id": SERVICE, "version": "test-1"}
                    or not isinstance(args, dict) or set(args) != {"case"} or args["case"] not in CASES):
                return self.reply(400, {})
            result = run_case(args["case"])
            eid = "synthetic-" + secrets.token_hex(16)
            result_digest = sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
            traces[eid] = {"contract": "de.business-evidence/1.0", "execution_id": eid, "status": "SUCCESS",
                           "provenance": MARKER, "answer": result, "verification": {"result_digest": "sha256:" + result_digest}}
            return self.reply(200, {"status": "SUCCESS", "service_execution_id": eid, "result": result,
                                    "step_executions": [{"execution_id": eid}]})

        def do_GET(self):
            if not self.scoped("evidence_read"):
                return self.reply(403, {})
            parts = self.path.split("/")
            if len(parts) != 6 or parts[1:4] != ["internal", "v1", "executions"] or parts[5] != "evidence":
                return self.reply(404, {})
            fact = traces.get(parts[4])
            if not fact:
                return self.reply(403, {})
            return self.reply(200, {"execution_id": parts[4], "status": "SUCCESS", "business_evidence": fact})

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def verify(call):
    assert call("list_business_capabilities", {})["items"][0]["provenance"] == MARKER
    call("invoke_business_service", {"service_id": "replenishment-gap", "version": "v1.2", "arguments": {}},
         error_code="SCOPE_DENIED")
    for case in CASES:
        request = {"service_id": SERVICE, "version": "test-1", "arguments": {"case": case},
                   "request_key": f"synthetic-{case}"}
        job = call("submit_service_execution", request)
        assert call("submit_service_execution", request)["execution_handle"] == job["execution_handle"]
        for _ in range(50):
            status = call("get_service_execution_status", {"execution_handle": job["execution_handle"]})
            if status["status"] == "SUCCEEDED":
                break
            assert status["status"] in {"QUEUED", "RUNNING"}
            time.sleep(.02)
        else:
            raise RuntimeError("Synthetic execution did not finish")
        execution = status["execution"]
        expected = run_case(case)
        assert execution["result"] == expected and expected["provenance"] == MARKER
        evidence = call("get_execution_trace", {"execution_id": execution["execution_ids"][0]})
        expected_digest = sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
        assert evidence["provenance"] == MARKER and evidence["answer"] == expected
        assert evidence["verification"]["result_digest"] == "sha256:" + expected_digest
        print(f"{case}: synthetic MCP submission, deduplication, terminal result and matching test evidence PASS")
    call("get_execution_trace", {"execution_id": "not-in-synthetic-scope"}, error_code="SCOPE_DENIED")


def main():
    service, client = (secrets.token_urlsafe(32) for _ in range(2))
    tools = ("list_business_capabilities", "invoke_business_service", "submit_service_execution",
             "get_service_execution_status", "get_execution_trace")
    delegations = {PURPOSES[name]: secrets.token_urlsafe(32) for name in tools}
    with running(adapter(service, delegations)) as upstream:
        broker = Broker(dict(de_url=upstream, abc_url=upstream, service_token=service, client_token=client,
                             expires_at=int(time.time()) + 60, release_id="synthetic-test", turn_id="synthetic-smoke",
                             delegations=delegations, tools=tools, service_refs=[{"service_id": SERVICE, "version": "test-1"}]))
        with running(serve(broker, 0)) as url, tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "client-token"
            with os.fdopen(os.open(token_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
                f.write(client)
            env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(token_file), "COGNARA_MCP_BROKER_URL": url}
            with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=MCP, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as proc:
                try:
                    verify(envelopes(proc))
                finally:
                    proc.stdin.close()
    print("SYNTHETIC_ONLY: real MCP stdio/broker; test HTTP adapter; no business writes, real E/C2 not validated")


if __name__ == "__main__":
    main()
