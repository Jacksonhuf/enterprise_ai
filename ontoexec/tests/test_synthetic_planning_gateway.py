from contextlib import contextmanager
from hashlib import sha256
import json
import secrets
from threading import Thread

import httpx
import pytest

from app.synthetic_planning import run_case
from app.synthetic_planning_gateway import MARKER, SERVICES, VERSION, make_server


@contextmanager
def gateway():
    service, evidence = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    delegations = {"application_turn": secrets.token_urlsafe(24), "evidence_read": evidence}
    server = make_server(service, delegations)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}", trust_env=False, timeout=4) as c:
            def headers(purpose, request_id="test-request"):
                return {"Authorization": "Bearer " + service, "X-Invocation-Purpose": purpose,
                        "X-Delegation-Token": delegations[purpose], "X-Request-ID": request_id}
            yield c, headers, service, evidence
    finally:
        server.shutdown()
        thread.join()


def test_discovery_and_runtime_authentication():
    with gateway() as (c, headers, service, evidence):
        assert c.post("/internal/v1/services/discover", json={"channel": "INTERNAL_APPLICATION"}).status_code == 403
        ok = c.post("/internal/v1/services/discover", headers=headers("application_turn"),
                    json={"channel": "INTERNAL_APPLICATION"})
        assert ok.status_code == 200
        items = ok.json()["items"]
        assert {item["service_id"] for item in items} == set(SERVICES)
        assert all(item["provenance"] == MARKER for item in items)
        assert all(item["input_schema"]["additionalProperties"] is False for item in items)
        assert c.post("/internal/v1/services/discover",
                      headers={**headers("application_turn"), "X-Request-ID": "bad id with space"},
                      json={"channel": "INTERNAL_APPLICATION"}).status_code == 403
        wrong = headers("application_turn")
        wrong["X-Delegation-Token"] = evidence
        assert c.post("/internal/v1/services/discover", headers=wrong,
                      json={"channel": "INTERNAL_APPLICATION"}).status_code == 403


def test_invocation_idempotency_conflict_arguments_and_evidence_binding():
    with gateway() as (c, headers, _, _):
        payload = {"service_ref": {"service_id": "synthetic-planning-atp", "version": VERSION},
                   "channel": "INTERNAL_APPLICATION", "arguments": {}}
        h = {**headers("application_turn"), "Idempotency-Key": "one-intent"}
        response = c.post("/internal/v1/service-executions", headers=h, json=payload)
        assert response.status_code == 200 and response.json()["result"] == run_case("atp")
        eid = response.json()["service_execution_id"]
        again = c.post("/internal/v1/service-executions", headers=h, json=payload)
        assert again.json()["service_execution_id"] == eid
        changed = c.post("/internal/v1/service-executions", headers=h,
                         json={**payload, "arguments": {"unexpected": 1}})
        assert changed.status_code in {400, 409}
        # A second no-key dispatch must be independent, not deduplicated.
        a = c.post("/internal/v1/service-executions", headers=headers("application_turn"), json=payload)
        b = c.post("/internal/v1/service-executions", headers=headers("application_turn"), json=payload)
        assert a.json()["service_execution_id"] != b.json()["service_execution_id"]
        evidence = c.get(f"/internal/v1/executions/{eid}/evidence", headers=headers("evidence_read"))
        assert evidence.status_code == 200
        body = evidence.json()["business_evidence"]
        assert body["provenance"] == MARKER and body["answer"] == run_case("atp")
        expected = "sha256:" + sha256(json.dumps(body["answer"], sort_keys=True).encode()).hexdigest()
        assert body["verification"]["result_digest"] == expected
        assert body["basis"]["limits"][0].startswith(MARKER)
        assert c.get(f"/internal/v1/executions/{eid}/evidence",
                     headers=headers("application_turn")).status_code == 403
        assert c.get("/internal/v1/executions/unknown/evidence",
                     headers=headers("evidence_read")).status_code == 403


@pytest.mark.parametrize("payload", [
    {"service_ref": {"service_id": "unknown", "version": VERSION}, "channel": "INTERNAL_APPLICATION", "arguments": {}},
    {"service_ref": {"service_id": "synthetic-planning-q13", "version": "wrong"}, "channel": "INTERNAL_APPLICATION", "arguments": {}},
    {"service_ref": {"service_id": "synthetic-planning-q13", "version": VERSION}, "channel": "INTERNAL_APPLICATION", "arguments": {"x": 1}},
    {"service_ref": {"service_id": "synthetic-planning-q13", "version": VERSION}, "channel": "PUBLIC", "arguments": {}},
])
def test_invalid_invocations_are_rejected_before_execution(payload):
    with gateway() as (c, headers, _, _):
        assert c.post("/internal/v1/service-executions", headers=headers("application_turn"),
                      json=payload).status_code == 400
