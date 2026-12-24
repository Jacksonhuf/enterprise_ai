"""Run synthetic cases through the real MCP stdio client and loopback broker.

The upstream is an explicitly marked test-only HTTP service, not the deployed
E/C2 services. It uses ephemeral ports, in-memory evidence and disposable
credentials. No business database is written and no real entitlement changes.
"""

from contextlib import contextmanager
from hashlib import sha256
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
from app.synthetic_planning_gateway import MARKER, SERVICES, VERSION, make_server
from business_mcp.mcp_broker import Broker, PURPOSES, serve
from smoke_shared_demo import envelopes

CASES = tuple(SERVICES.values())
SERVICE_IDS = tuple(SERVICES)


@contextmanager
def running(server):
    with server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def verify(call):
    capabilities = call("list_business_capabilities", {})["items"]
    assert {item["service_id"] for item in capabilities} == set(SERVICE_IDS)
    assert all(item["provenance"] == MARKER for item in capabilities)
    assert all(item["input_schema"]["additionalProperties"] is False for item in capabilities)
    # A real service not referenced by this isolated grant is still denied.
    call("invoke_business_service", {"service_id": "replenishment-gap", "version": "v1.2", "arguments": {}},
         error_code="SCOPE_DENIED")
    # Exercise the synchronous path with one synthetic case; all three async.
    sync = call("invoke_business_service", {"service_id": "synthetic-planning-q13", "version": VERSION,
                                            "arguments": {}})
    assert sync["status"] == "SUCCESS" and sync["result"] == run_case("q13")
    evidence = call("get_execution_trace", {"execution_id": sync["execution_ids"][0]})
    assert evidence["provenance"] == MARKER and evidence["answer"] == sync["result"]
    assert evidence["basis"]["limits"][0].startswith(MARKER)
    digest = "sha256:" + sha256(json.dumps(sync["result"], sort_keys=True).encode()).hexdigest()
    assert evidence["verification"]["result_digest"] == digest
    for case in CASES:
        service_id = next(name for name, value in SERVICES.items() if value == case)
        request = {"service_id": service_id, "version": VERSION, "arguments": {},
                   "request_key": f"synthetic-{case}"}
        job = call("submit_service_execution", request)
        assert call("submit_service_execution", request)["execution_handle"] == job["execution_handle"]
        for _ in range(100):
            status = call("get_service_execution_status", {"execution_handle": job["execution_handle"]})
            if status["status"] == "SUCCEEDED":
                break
            assert status["status"] in {"QUEUED", "RUNNING"}
            time.sleep(0.01)
        else:
            raise RuntimeError("Synthetic execution did not finish")
        execution = status["execution"]
        expected = run_case(case)
        assert execution["result"] == expected and expected["provenance"] == MARKER
        evidence = call("get_execution_trace", {"execution_id": execution["execution_ids"][0]})
        expected_digest = sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
        assert evidence["provenance"] == MARKER and evidence["answer"] == expected
        assert evidence["basis"]["limits"][0].startswith(MARKER)
        assert evidence["verification"]["result_digest"] == "sha256:" + expected_digest
        print(f"{case}: synthetic MCP discovery, async dedup, result and matching test evidence PASS")
    call("get_execution_trace", {"execution_id": "not-in-synthetic-scope"}, error_code="SCOPE_DENIED")


def main():
    service, client = (secrets.token_urlsafe(32) for _ in range(2))
    tools = ("list_business_capabilities", "invoke_business_service", "submit_service_execution",
             "get_service_execution_status", "get_execution_trace")
    delegations = {PURPOSES[name]: secrets.token_urlsafe(32) for name in tools}
    with running(make_server(service, delegations)) as upstream:
        broker = Broker(dict(
            de_url=upstream, abc_url=upstream, service_token=service, client_token=client,
            expires_at=int(time.time()) + 60, release_id="synthetic-test", turn_id="synthetic-smoke",
            delegations=delegations, tools=tools,
            service_refs=[{"service_id": name, "version": VERSION} for name in SERVICE_IDS],
        ))
        with running(serve(broker, 0)) as url, tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "client-token"
            with os.fdopen(os.open(token_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
                f.write(client)
            env = {**os.environ, "COGNARA_MCP_CLIENT_TOKEN_FILE": str(token_file),
                   "COGNARA_MCP_BROKER_URL": url}
            with subprocess.Popen([sys.executable, "-m", "business_mcp.mcp_server"], cwd=MCP, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as proc:
                try:
                    verify(envelopes(proc))
                finally:
                    proc.stdin.close()
    print("SYNTHETIC_ONLY: real MCP stdio/broker; isolated test HTTP service; no business writes or real E/C2 governance")


if __name__ == "__main__":
    main()
