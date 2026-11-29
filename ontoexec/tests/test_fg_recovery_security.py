"""FGX-14 recovery without async hints must reauthorize trusted execution records."""
from __future__ import annotations

from pathlib import Path
import sys
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_idempotency as ids
from app.fg_api import app

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"}
DIGEST = "sha256:" + "1" * 64


@pytest.fixture
def plane(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ids, "DATA_DIR", tmp_path)
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("DE_FG_URL", "http://fg-fixture.invalid")
    principal = dict(OWNER)
    denied = set()
    checks = []

    def callback(url, **kwargs):
        body = kwargs.get("json") or {}
        if url.endswith("identity/introspect"):
            payload = {"active": True, "principal_context": principal}
        elif url.endswith("authorization/check"):
            checks.append(body)
            payload = {"decision": "DENY" if body["action"] in denied else "ALLOW"}
        elif url.endswith(("audit-events", "usage-events")):
            payload = {
                "event_id": body["event_id"],
                "receipt_status": "ACCEPTED",
            }
        else:
            raise AssertionError(url)
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    with patch("app.fg_api.httpx.post", side_effect=callback):
        yield TestClient(app), principal, denied, checks


def seed(operation="SERVICE_EXECUTION", **overrides):
    asset = operation == "DIRECT_EXECUTION"
    row = {"operation": operation, "digest": DIGEST, "owner": dict(OWNER),
           "resource": {"type": "ASSET" if asset else "SERVICE", "id": "metric-1" if asset else "svc-1",
                        "actions": ["execution.invoke", "asset.context.read"] if asset else ["service.invoke"]},
           "result": {"status": "SUCCESS", "result": {"summary": "private-result"}},
           "execution_id": "exec-1", "service_execution_id": "service-exec-1"}
    row.update(overrides)
    ids._save({ids._record_key(ids.owner_key(OWNER), operation, "key-1"): row})


def recover(plane, operation="SERVICE_EXECUTION", **overrides):
    body = {"operation": operation, "idempotency_key": "key-1", "request_digest": DIGEST}
    body.update(overrides)
    return plane[0].post("/internal/v1/execution-requests/lookup", json=body, headers={
        "Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
        "X-Request-ID": "recovery-security-1",
        "X-Invocation-Purpose": "execution_recovery"})


@pytest.mark.parametrize("operation", ["SERVICE_EXECUTION", "DIRECT_EXECUTION"])
def test_authorized_record_is_recovered_with_current_checks(plane, operation):
    seed(operation)
    response = recover(plane, operation)
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "COMPLETED"
    assert "private-result" in response.text
    expected = {"service.invoke"} if operation == "SERVICE_EXECUTION" else {"execution.invoke", "asset.context.read"}
    assert {c["action"] for c in plane[3]} == expected


@pytest.mark.parametrize("operation,action", [("SERVICE_EXECUTION", "service.invoke"),
    ("DIRECT_EXECUTION", "execution.invoke"), ("DIRECT_EXECUTION", "asset.context.read")])
def test_revocation_blocks_cached_recovery(plane, operation, action):
    seed(operation)
    plane[2].add(action)
    response = recover(plane, operation)
    assert response.status_code == 403, response.text
    assert "private-result" not in response.text


@pytest.mark.parametrize("field", ["tenant_id", "actor_user_id", "application_id"])
def test_another_principal_does_not_read_record(plane, field):
    seed()
    plane[1][field] = {"tenant_id": "43", "actor_user_id": "u2", "application_id": "app2"}[field]
    response = recover(plane)
    assert response.status_code == 200, response.text
    assert response.json()["state"] == "UNKNOWN"
    assert "private-result" not in response.text


def test_colliding_legacy_owner_key_cannot_substitute_trusted_binding(plane):
    # A colon-delimited key alone is not proof of ownership.
    principal = plane[1]
    principal.update(tenant_id="42", application_id="app:x", actor_user_id="u1")
    stored = dict(OWNER, application_id="app", actor_user_id="x:u1")
    assert ids.owner_key(principal) == ids.owner_key(stored)
    seed(owner=stored)
    data = ids._load()
    row = next(iter(data.values()))
    ids._save({ids._record_key(ids.owner_key(principal), "SERVICE_EXECUTION", "key-1"): row})
    response = recover(plane)
    assert response.status_code == 404, response.text
    assert "private-result" not in response.text


@pytest.mark.parametrize("field,value", [("owner", None), ("resource", None),
    ("resource", {"type": "SERVICE", "id": "svc-1", "actions": []})])
def test_unbound_or_malformed_legacy_record_fails_closed(plane, field, value):
    seed(**{field: value})
    response = recover(plane)
    assert response.status_code == 404, response.text
    assert "private-result" not in response.text


def test_digest_conflict_is_checked_after_current_authorization(plane):
    seed()
    response = recover(plane, request_digest="sha256:" + "2" * 64)
    assert response.status_code == 409, response.text
    assert plane[3]


@pytest.mark.parametrize("digest", ["sha256:aa", "sha256:" + "A" * 64, "sha256:" + "x" * 64])
def test_invalid_digest_rejected_before_record_access(plane, digest):
    seed()
    response = recover(plane, request_digest=digest)
    assert response.status_code == 400, response.text
    assert not plane[3]


def test_unknown_request_does_not_trust_cancel_hints(plane):
    from app.fg_cancel_intent import record_intent
    record_intent("someone-elses-execution")
    response = recover(plane, execution_id="someone-elses-execution")
    assert response.status_code == 200
    assert response.json() == {"operation": "SERVICE_EXECUTION", "state": "UNKNOWN", "safe_to_resubmit_same_key": False}


@pytest.mark.parametrize("capability,actions", [
    ("BASIC_RULE", {"execution.invoke"}),
    ("BASIC_METRIC", {"execution.invoke", "asset.context.read"}),
])
def test_direct_execution_persists_trusted_recovery_binding(plane, monkeypatch, capability, actions):
    from app.fg_support import issue_context_receipt

    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    with patch("app.fg_api.store.get_task", return_value=None), \
            patch("app.fg_api.d.handle", return_value=({"status": "SUCCESS", "execution_id": "exec-1"}, 200)):
        preconditions = (
            {
                "context_receipt": issue_context_receipt(
                    OWNER,
                    {"asset-1": "v1"},
                    "EXECUTION_CONTEXT",
                )
            }
            if capability == "BASIC_METRIC"
            else None
        )
        body = {
            "capability_type": capability,
            "target": {"asset_id": "asset-1"},
            "payload": (
                {
                    "parameters": {},
                }
                if capability == "BASIC_METRIC"
                else {
                    "rule_ref": "rule.fixture",
                    "inputs": {},
                }
            ),
        }
        if preconditions is not None:
            body["preconditions"] = preconditions
        response = plane[0].post("/internal/v1/executions", json={
            **body,
        }, headers={"Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
                    "X-Request-ID": "recovery-direct-binding",
                    "X-Invocation-Purpose": "application_turn", "Idempotency-Key": "key-1"})
    assert response.status_code == 200, response.text
    row = ids.record_for(ids.owner_key(OWNER), "DIRECT_EXECUTION", "key-1")
    assert row["owner"] == OWNER
    assert row["resource"]["id"] == "asset-1"
    plane[3].clear()
    recovered = recover(plane, "DIRECT_EXECUTION", request_digest=row["digest"])
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["execution_result"] == response.json()
    assert {c["action"] for c in plane[3]} == actions
