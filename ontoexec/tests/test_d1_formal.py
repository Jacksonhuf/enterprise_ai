"""专项一 · formal dispatch and semantic intent at the trusted boundary."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import c2_inproc, d, fg_api, fg_idempotency, formal_execution
from app.errors import DeError
from app.fg_context import authorization
from test_p73_steps import budget
from test_fg_direct_execution_contract import BODY, HEADERS, _callback


def test_go_nested_query_count_and_unknown_fields():
    payload = {"query_ir": {"query": {"object_item": "room", "operation": "COUNT"},
                            "config": {}, "call_id": "req-1"}}
    assert c2_inproc.query_spec(payload)["limit"] is None
    for extra in ({"filters": [{"x": "y"}]}, {"sql": "ignored"}, {"descending": "false"}):
        with pytest.raises(DeError):
            c2_inproc.query_spec({"query_ir": dict(object_item="room", **extra)})


def test_formal_http_and_host_agree_then_recheck_replay(budget, monkeypatch, tmp_path):
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "direct-contract-token")
    monkeypatch.setenv("DE_FG_URL", "http://callback.invalid")
    monkeypatch.setattr(fg_idempotency, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fg_api, "flush_event_outbox", lambda *_: None)
    monkeypatch.setattr(fg_api, "deliver_staged_completion_events", lambda *_: None)
    monkeypatch.setattr(fg_api.httpx, "post", _callback([]))
    ports = c2_inproc.configured()
    seen = []
    def delegate(auth):
        seen.append(auth.native_principal())
        return "trusted" if auth.native_principal()["user_id"] == "u1" else None
    monkeypatch.setattr(c2_inproc, "_delegated", delegate)
    env = budget.call("balance")["env"]
    base = dict(asset_id="remaining", digest="1"*64, revision=1, lifecycle_revision=1)
    selection = dict(base=base, target=env["target"], capability_type="BASIC_METRIC")
    ports.term_workbench = SimpleNamespace(execution_targets=lambda token, domain, name, **kw: [selection])
    selected, = formal_execution.candidates("budget", "余额")
    auth = authorization.set(SimpleNamespace(native_principal=lambda: env["principal_context"]))
    try:
        assert formal_execution.describe_inputs(selected, "select")["unit"] == "CNY"
        with pytest.raises(DeError, match="正式目标"):
            formal_execution.describe_inputs(dict(selected, base=dict(base, revision=2)), "stale")
        rule = dict(base=dict(base, asset_id="limit", digest="2"*64),
                    target=dict(asset_id="limit", asset_version="1"), capability_type="BASIC_RULE")
        ports.rule_workbench.rule_inputs = lambda _, base, call: dict(
            base=base, inputs=[{"name": "amount", "datatype": "decimal", "unit": "CNY"}])
        assert formal_execution.describe_inputs(rule, "rule")["inputs"][0]["name"] == "amount"
    finally:
        authorization.reset(auth)
    actual, status = d.handle(env)
    assert status == 200 and actual["data"]["value"] == "80.00"
    assert d.handle(env)[0] == actual
    body = dict(BODY, target={"asset_id": "remaining"}, capability_type="BASIC_METRIC",
                payload=dict(parameters={}, filters=[], dimensions=[]))
    with TestClient(fg_api.app) as client:
        def submit():
            return client.post("/internal/v1/executions", json=body, headers=HEADERS)
        response = submit()
        assert response.status_code == 200, response.text
        assert response.json()["result"] == actual["data"]
        assert submit().json() == response.json()
        assert seen and budget.reads == 2
        budget.allowed = False
        assert submit().status_code == 403
        lookup = dict(operation="DIRECT_EXECUTION", idempotency_key=HEADERS["Idempotency-Key"],
                      request_digest=fg_idempotency.request_digest(body))
        retry = client.post("/internal/v1/execution-requests/lookup", json=lookup,
                            headers={**HEADERS, "X-Invocation-Purpose": "execution_recovery"})
        assert retry.status_code == 403, retry.text
        assert d.handle(env)[1] == 403
        budget.allowed = True
        budget.batch = "next"
        assert submit().status_code == 409
        assert budget.reads == 2


def test_no_model_supplied_execution_authority(budget):
    for extra in ({"dimensions": ["site"]}, {"filters": [{"property": "x", "operator": "eq", "value": 1}]},
                  {"metric_ref": "metric.any"}, {"value": 44}, {"parameters": {"new": 42}}):
        env = budget.call("balance")["env"]
        env["payload"].update(extra)
        assert d.handle(env)[1] in (400, 422)
    assert budget.reads == 0
