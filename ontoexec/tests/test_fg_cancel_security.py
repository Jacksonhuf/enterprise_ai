"""R14 execution cancellation ownership, current authorization and replay isolation."""
from pathlib import Path
import sys
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_cancel, fg_idempotency as ids
from app.fg_api import app
from app.fg_in_flight import service_execution_in_flight

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"}
RESOURCE = {"type": "SERVICE", "id": "service-1", "actions": ["service.invoke"]}


@pytest.fixture
def plane(tmp_path, monkeypatch):
    for module in (config, ids):
        monkeypatch.setattr(module, "DATA_DIR", tmp_path)
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.setenv("DE_FG_URL", "http://fg-fixture.invalid")
    monkeypatch.setenv("DE_FG_ASYNC_ABORT", "0")
    principal, denied, checks = dict(OWNER), set(), []

    def callback(url, **kwargs):
        if url.endswith("identity/introspect"):
            data = {"active": True, "principal_context": principal}
        elif url.endswith("authorization/check"):
            body = kwargs["json"]
            checks.append(body)
            data = {"decision": "DENY" if body["action"] in denied else "ALLOW"}
        else:
            raise AssertionError(url)
        return httpx.Response(200, json=data, request=httpx.Request("POST", url))

    with patch("app.fg_api.httpx.post", side_effect=callback):
        yield TestClient(app), principal, denied, checks, tmp_path


def completed(kind="service-executions", suffix="1", owner=None):
    principal = dict(OWNER if owner is None else owner)
    service = kind == "service-executions"
    ids.save_completed(ids.owner_key(principal), "SERVICE_EXECUTION" if service else "DIRECT_EXECUTION",
        "execution-key-" + suffix, "sha256:" + "a" * 64, {"status": "SUCCESS"},
        execution_id="exec-" + suffix, service_execution_id="svc-" + suffix if service else "",
        principal=principal, resource=RESOURCE if service else {
            "type": "ASSET", "id": "metric-1", "actions": ["execution.invoke", "asset.context.read"]})
    return ("svc-" if service else "exec-") + suffix


def cancel(plane, kind, target, key="cancel-key"):
    return plane[0].post(f"/internal/v1/{kind}/{target}/cancel", json={"reason": "user_stop"}, headers={
        "Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
        "X-Request-ID": "cancel-security-1",
        "X-Invocation-Purpose": "execution_cancel", "Idempotency-Key": key})


@pytest.mark.parametrize("kind", ["executions", "service-executions"])
def test_completed_cancel_authorizes_before_replay(plane, kind):
    target = completed(kind)
    first = cancel(plane, kind, target)
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "ALREADY_TERMINAL"
    assert cancel(plane, kind, target).json() == first.json()
    assert len(plane[3]) >= 2
    plane[2].add("execution.invoke" if kind == "executions" else "service.invoke")
    denied = cancel(plane, kind, target)
    assert denied.status_code == 403, denied.text
    assert "cancel_request_id" not in denied.json()


@pytest.mark.parametrize("kind", ["executions", "service-executions"])
@pytest.mark.parametrize("field", ["tenant_id", "actor_user_id", "application_id"])
def test_other_principal_cannot_cancel_or_replay(plane, kind, field):
    target = completed(kind)
    assert cancel(plane, kind, target).status_code == 200
    before = {p.name: p.read_bytes() for p in plane[4].iterdir()}
    plane[1][field] = {"tenant_id": "43", "actor_user_id": "u2", "application_id": "app2"}[field]
    denied = cancel(plane, kind, target)
    assert denied.status_code == 404, denied.text
    assert {p.name: p.read_bytes() for p in plane[4].iterdir()} == before


@pytest.mark.parametrize("kind", ["executions", "service-executions"])
def test_unknown_target_does_not_create_intent_abort_or_replay(plane, kind):
    response = cancel(plane, kind, "unknown")
    assert response.status_code == 404, response.text
    assert list(plane[4].iterdir()) == []


@pytest.mark.parametrize("kind", ["executions", "service-executions"])
def test_same_key_different_target_conflicts(plane, kind):
    first = completed(kind, "1")
    second = completed(kind, "2")
    assert cancel(plane, kind, first).status_code == 200
    response = cancel(plane, kind, second)
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_same_key_is_scoped_to_endpoint_and_principal(plane):
    one = cancel(plane, "executions", completed("executions"))
    two = cancel(plane, "service-executions", completed())
    plane[1]["actor_user_id"] = "u2"
    third = cancel(plane, "service-executions", completed(suffix="2", owner=plane[1]))
    assert one.status_code == two.status_code == third.status_code == 200
    assert len({r.json()["cancel_request_id"] for r in (one, two, third)}) == 3


def test_direct_metric_cancel_checks_context_permission(plane):
    plane[2].add("asset.context.read")
    response = cancel(plane, "executions", completed("executions"))
    assert response.status_code == 403, response.text
    assert not (plane[4] / "fg_cancel_requests.json").exists()


def test_legacy_completed_record_is_not_claimed(plane):
    ids.save_completed(ids.owner_key(OWNER), "SERVICE_EXECUTION", "legacy", "sha256:aa",
                       {"status": "SUCCESS"}, service_execution_id="legacy-svc")
    response = cancel(plane, "service-executions", "legacy-svc")
    assert response.status_code == 404, response.text


def test_legacy_inflight_record_is_not_claimed(plane):
    with service_execution_in_flight("legacy-svc"):
        response = cancel(plane, "service-executions", "legacy-svc")
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("abort", [False, True])
@pytest.mark.parametrize("field", ["tenant_id", "actor_user_id", "application_id"])
def test_trusted_inflight_cancel_checks_owner_and_permission(plane, monkeypatch, abort, field):
    monkeypatch.setenv("DE_FG_ASYNC_ABORT", "1" if abort else "0")
    with service_execution_in_flight("live-svc", "live-exec", principal=OWNER, resource=RESOURCE):
        plane[1][field] = {"tenant_id": "43", "actor_user_id": "u2", "application_id": "app2"}[field]
        assert cancel(plane, "service-executions", "live-svc").status_code == 404
        plane[1].update(OWNER)
        plane[2].add("service.invoke")
        assert cancel(plane, "service-executions", "live-svc").status_code == 403
        assert not (plane[4] / "fg_abort_signals.json").exists()
        assert not (plane[4] / "fg_cancel_intents.json").exists()
        plane[2].clear()
        allowed = cancel(plane, "service-executions", "live-svc")
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["status"] == "ACCEPTED"
        from app.fg_abort_signal import clear_abort, abort_requested
        clear_abort("live-svc")
        child = cancel(plane, "executions", "live-exec")
        assert child.status_code == 200, child.text
        assert abort_requested("live-svc") is abort
        assert not abort_requested("live-exec")


def test_endpoint_cannot_substitute_service_and_child_ids(plane):
    completed()
    assert cancel(plane, "executions", "svc-1").status_code == 404
    assert cancel(plane, "service-executions", "exec-1").status_code == 404


def test_unscoped_legacy_cancel_cache_cannot_be_replayed(plane):
    fg_cancel.record("cancel-key", {"target_id": "other-execution", "status": "CANCEL_ACCEPTED",
                                    "cancel_request_id": "private-cancel"})
    response = cancel(plane, "service-executions", completed())
    assert response.status_code == 200, response.text
    assert response.json()["target_id"] == "svc-1"
    assert "private-cancel" not in response.text


@pytest.mark.parametrize("key,value", [("owner", None), ("resource", None),
    ("resource", {"type": "SERVICE", "id": "service-1", "actions": []})])
def test_corrupt_trusted_bindings_fail_without_side_effects(plane, key, value):
    target = completed()
    data = ids._load()
    next(iter(data.values()))[key] = value
    ids._save(data)
    response = cancel(plane, "service-executions", target)
    assert response.status_code == 404, response.text
    assert not (plane[4] / "fg_cancel_requests.json").exists()
