"""Regression of reviewed tasks, independent of any specific asset or scenario."""

from types import SimpleNamespace

import pytest

from app import b2_execution as b, d3
from app.errors import DeError


def literal(n):
    return dict(source="VALUE", datatype="integer", value=n)


def compare(name, op, left, right):
    return dict(name=name, op="COMPARE", operator=op, left=left, right=right)


def example():
    ref = dict(object_id="rate-99")
    quantity = dict(source="METRIC", reference=ref, datatype="decimal", scale=2, unit="%")
    decision = [compare("cutoff", "GE", quantity, dict(source="INPUT", name="n"))]
    expr = dict(schema_version=2, constraint="HARD", applies=None, policy="STRONG_KLEENE", decision=decision)
    metric = dict(mode="RESULT", requested=dict(unit="%", grain="weekly"), scale=2, datatype="decimal", metric=ref)
    return dict(expression=expr, inputs=dict(n=literal(50)), metrics={"rate-99": metric})


def test_definition_changes_judgment_without_registration():
    task = example()
    expr = task["expression"]
    assert b.supports_rule(expr, task["metrics"])
    assert b.judge(task, lambda m: "50.00")[0]["outcome"] == "SATISFIED"
    expr["decision"][0]["operator"] = "GT"
    assert b.judge(task, lambda m: "50.00")[0]["outcome"] == "UNSATISFIED"
    expr["applies"] = [compare("required", "LT", literal(5), literal(3))]
    assert b.judge(task, lambda m: pytest.fail("out of scope"))[0]["outcome"] == "NOT_APPLICABLE"
    expr["applies"] = [expr["decision"][0]]
    result, findings = b.judge(task, lambda m: None)
    assert result["outcome"] == "UNKNOWN" and len(findings) == 1


@pytest.mark.parametrize("op,expected", [("OR", "SATISFIED"), ("AND", "UNKNOWN")])
def test_missing_policy_and_single_read(op, expected):
    task, calls = example(), []
    expr = task["expression"]
    expr["decision"] += [dict(expr["decision"][0], name="again"),
                         compare("valid", "EQ", literal(1), literal(1)),
                         dict(name="group", op=op, children=["cutoff", "again", "valid"])]
    out, _ = b.judge(task, calls.append)
    assert out["outcome"] == expected and len(calls) == 1
    expr["policy"] = "REQUIRE_COMPLETE"
    assert b.judge(task, calls.append)[0]["outcome"] == "UNKNOWN"
    expr["decision"].append(dict(name="inverse", op="NOT", children=["group"]))
    assert b.judge(task, lambda m: "80")[0]["outcome"] == "UNSATISFIED"


def test_unsupported_scope_and_formula():
    task = example()
    deps = task["metrics"]
    deps["other"] = dict(deps["rate-99"], requested=dict(unit="%", grain="daily"))
    assert not b.supports_rule(task["expression"], deps)
    del deps["other"]
    task["expression"]["decision"][0]["left"]["source"] = "PYTHON"
    assert not b.supports_rule(task["expression"], deps)


def test_dependency_denied_before_read(monkeypatch):
    task = dict(example(), base={}, review_ref="approved")
    task["metrics"]["rate-99"]["base"] = dict(asset_id="target")
    env = dict(task_id="one", target={}, principal_context={"user_id": "1"}, payload={}, capability_type="BASIC_RULE")
    asset = dict(handler_ref=b.RULE, reviewed_task=b._pin(env, task))
    monkeypatch.setattr(b, "resolve", lambda *args: task)
    monkeypatch.setattr(b, "_read", lambda m: pytest.fail("must not access C2"))
    monkeypatch.setattr(b.resolver, "g1", lambda: SimpleNamespace(decide=lambda *args: {"decision": "DENY"}))
    resolved = dict(asset=asset, envelope=env)
    with pytest.raises(DeError) as exc:
        b.execute(resolved)
    assert exc.value.code == "AUTHORIZATION_DENIED"
    env["principal_context"]["user_id"] = "2"
    with pytest.raises(DeError) as exc:
        b.execute(resolved)
    assert exc.value.code == "VERSION_INCOMPATIBLE"
    assert d3._snapshot(asset) == {"source": "B2_REVIEWED", "as_of": None}


def test_external_inputs_and_authorized_rule(monkeypatch):
    from app import asset_resolver, d1, d2
    from app.fg_context import authorization

    env = dict(task_id="task-900000", capability_type="BASIC_RULE",
               target=dict(asset_id="rule-1"),
               principal_context=dict(user_id="alice", application_id="app"),
               correlation_context=dict(request_id="request-1"), payload=dict(inputs={}))
    digest = "a" * 64
    asset = dict(kind="B2_RULE", digest=digest, lifecycle_revision=3, status="EFFECTIVE",
                 professional_ref=dict(object_id="price"))
    reader = SimpleNamespace(context=lambda *args: (dict(asset=asset), "5"))
    monkeypatch.setattr(asset_resolver, "configured", lambda: reader)
    monkeypatch.setattr(b.resolver, "g1", lambda: SimpleNamespace(decide=lambda *args: {"decision": "ALLOW"}))
    task = example()
    task["metrics"] = {}
    task["expression"]["decision"] = [compare("ok", "EQ", literal(3), literal(3))]
    task.update(rule=dict(kind="RULE", object_id="price", revision=5, digest=digest), review_ref="r5",
                base=dict(asset_id="rule-1", revision=5, lifecycle_revision=3, digest=digest))
    provider = SimpleNamespace(rule_workbench=SimpleNamespace(rule_task=lambda *args: task))
    monkeypatch.setattr(b.c2_inproc, "configured", lambda: provider)
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    trace = authorization.set("user")
    evidence = b.c2_inproc.evidence_var.set("user")
    try:
        resolved = d1.validate(env)
        assert env["payload"] == dict(inputs={})
        assert env["target"] == {"asset_id": "rule-1"} and resolved["asset"]["version"] == "5"
        assert d2.dispatch(resolved)["data"]["outcome"] == "SATISFIED"
        task["review_ref"] = "changed"
        with pytest.raises(DeError) as error:
            d2.dispatch(resolved)
        assert error.value.code == "VERSION_INCOMPATIBLE"
        env["target"]["asset_version"] = "4"
        with pytest.raises(DeError) as error:
            d1.validate(env)
        assert error.value.code == "VERSION_INCOMPATIBLE"
    finally:
        b.c2_inproc.evidence_var.reset(evidence)
        authorization.reset(trace)


def test_reviewed_result_rule_receipt_or_read_failure(monkeypatch):
    task = example()
    metric = task["metrics"]["rate-99"]
    request = SimpleNamespace(request_digest="query", config=SimpleNamespace(model_dump=lambda: {"revision": 8}))
    metric.update(request=request, base={"asset_id": "rate"}, review_ref="approved", result_key="line-1", batch="batch")
    metric["requested"].update(date_role="posted", start="2026-01-01", end="2026-01-08")
    result = SimpleNamespace(value="55.00", evidence_ref="source-1")
    ports = SimpleNamespace(c2_result=lambda token, req: result)
    monkeypatch.setattr(b.c2_inproc, "configured", lambda: ports)
    token = b.c2_inproc.evidence_var.set("user")
    try:
        value, receipt = b._read(metric)
        assert value == "55.00" and receipt["result_key"] == "line-1" and receipt["evidence_ref"] == "source-1"
        assert b.judge(task, lambda m: b._read(m)[0])[0]["outcome"] == "SATISFIED"
        result.evidence_ref = None
        with pytest.raises(DeError):
            b.judge(task, lambda m: b._read(m)[0])
        ports.c2_result = None
        with pytest.raises(DeError) as exc:
            b.judge(task, lambda m: b._read(m)[0])
        assert exc.value.code == "CAPABILITY_UNAVAILABLE"
    finally:
        b.c2_inproc.evidence_var.reset(token)


def test_metric_matches_exact_typed_parameters(monkeypatch):
    ref = dict(object_id="m", kind="METRIC", digest="d", revision=1)
    base = dict(asset_id="m1", digest="d", revision=1, lifecycle_revision=4)
    task = dict(metric=ref, base=base, request=SimpleNamespace(call_id="task"),
                requested={"arguments": [{"name": "year", "value": 1}]})
    wb = SimpleNamespace(metric_task=lambda *args: task)
    monkeypatch.setattr(b.c2_inproc, "configured", lambda: SimpleNamespace(metric_workbench=wb))
    token = b.c2_inproc.evidence_var.set("user")
    env = dict(target=dict(asset_id="m1", asset_version="1"), task_id="task", capability_type="BASIC_METRIC",
               payload=dict(parameters=dict(year=1)))
    asset = dict(handler_ref=b.METRIC, kind="B2_METRIC", id="m1", version="1", digest="d",
                 activation_revision=4, status="EFFECTIVE", b2_object_id="m")
    try:
        assert b.resolve(asset, env) is task
        for year in (True, "1", 1.0, 2):
            env["payload"]["parameters"]["year"] = year
            with pytest.raises(DeError) as exc:
                b.resolve(asset, env)
            assert exc.value.code == "INVALID_REQUEST"
    finally:
        b.c2_inproc.evidence_var.reset(token)
