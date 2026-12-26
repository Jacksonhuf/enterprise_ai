"""Cross-domain example using formal ports, real D1-D3 and a private evidence database."""

from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app import asset_resolver, c2_inproc, d, d3, quantity_results, resolver, store
from app.errors import DeError
from app.fg_context import authorization


@pytest.fixture
def budget(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "PLATFORM_DB", tmp_path / "steps.db")
    monkeypatch.setattr(d3, "audit", lambda _: None)
    store.init()
    monkeypatch.setenv("DE_FG_DOWNSTREAM", "integrated")
    state = SimpleNamespace(reads=0, allowed=True, operator="GE", batch="month", value="80.00")
    metric = dict(source="B2", kind="METRIC", object_id="remaining", revision=1, digest="1" * 64)
    rule = dict(source="B2", kind="RULE", object_id="limit", revision=1, digest="2" * 64)
    method = dict(asset_id="budget", revision=1, digest="3" * 64, lifecycle_revision=1)
    outputs = {s: dict(step_id=s, result_id=r, signature=ref["digest"], target=ref, asset_id=ref["object_id"],
                       activation_revision=1, shape=shape) for s, r, ref, shape in (
        ("balance", "available", metric, dict(role="available", unit="CNY")),
        ("evaluate", "decision", rule, {}))}
    state.outputs = outputs

    def view(token, base, step, result):
        assert token == "trusted" and base == method
        output = outputs[step]
        assert output["result_id"] == result
        return dict(output=output, necessity="REQUIRED",
                    sources=[dict(outputs["balance"], purpose="额度上限")] if step == "evaluate" else [])

    def read(token, request):
        state.reads += 1
        return SimpleNamespace(value=state.value, evidence_ref="source-1")

    config = SimpleNamespace(model_dump=lambda **_: {"revision": 8})

    def metric_task(token, base, call_id):
        request = SimpleNamespace(call_id=call_id, request_digest="query", config=config)
        return dict(metric=metric, base=base, mode="RESULT", request=request, result_key="department",
                    review_ref="r1", batch=state.batch, datatype="decimal", scale=2,
                    requested=dict(unit="CNY", grain="department", arguments=[], date_role="period",
                                   start="2026-01-01", end="2026-02-01"))

    def rule_task(token, base, inputs, call_id):
        target = dict(base, asset_id="remaining", digest=metric["digest"])
        dependency = ports.metric_workbench.metric_task(token, target, call_id + ".0")
        quantity = dict(source="METRIC", reference=metric, unit="CNY", datatype="decimal", scale=2)
        node = dict(op="COMPARE", operator=state.operator, name="check", left=quantity,
                    right=dict(source="INPUT", name="amount"))
        return dict(base=base, rule=rule, review_ref="r2", metrics={"remaining": dependency},
                    inputs=dict(amount=dict(source="VALUE", datatype="decimal", value=inputs["amount"])),
                    expression=dict(schema_version=2, constraint="HARD", policy="REQUIRE_COMPLETE",
                                    applies=None, decision=[node]))

    def context(token, uid, level):
        ref = next(ref for ref in (metric, rule) if ref["object_id"] == uid)
        return dict(asset=dict(kind="B2_" + ref["kind"], professional_ref=ref, status="EFFECTIVE",
                               digest=ref["digest"], lifecycle_revision=1)), "1"

    ports = SimpleNamespace(method_workbench=SimpleNamespace(step_contract=view),
                            metric_workbench=SimpleNamespace(metric_task=metric_task),
                            rule_workbench=SimpleNamespace(rule_task=rule_task),
                            c2_result=read, authorize_metric_reuse=lambda *args: state.allowed)
    monkeypatch.setattr(c2_inproc, "configured", lambda: ports)
    monkeypatch.setattr(asset_resolver, "configured", lambda: SimpleNamespace(context=context))
    monkeypatch.setattr(resolver, "g1", lambda: SimpleNamespace(decide=lambda *args: {"decision": "ALLOW"}))

    def call(step, refs=()):
        out = outputs[step]
        env = dict(task_id=uuid4().hex, capability_type="BASIC_" + out["target"]["kind"],
                   target=dict(asset_id=out["asset_id"], asset_version="1"),
                   principal_context=dict(user_id="alice", application_id="app"),
                   correlation_context=dict(request_id=uuid4().hex),
                   payload=dict(parameters={}) if step == "balance" else dict(inputs=dict(amount="80.00")))
        selection = dict(base=deepcopy(method), step_id=step, result_id=out["result_id"],
                         run_id="run-1", evidence=list(refs))
        return dict(env=env, step=selection)

    state.call = call
    trace, identity = authorization.set("trusted"), c2_inproc.evidence_var.set("trusted")
    try:
        yield state
    finally:
        c2_inproc.evidence_var.reset(identity)
        authorization.reset(trace)


def run(request):
    result, status = d.handle(**request)
    assert status == 200, result["error"]
    return result


def test_budget_reuses_only_verified_result(budget):
    producer = budget.call("balance")
    value = run(producer)
    assert run(producer) == value
    consumer = budget.call("evaluate", [value["evidence_ref"]])
    result = run(consumer)
    assert result["data"]["outcome"] == "SATISFIED"
    receipt = store.get_evidence(result["evidence_ref"])["upstream"]["receipt"]
    assert receipt["dependencies"][0]["prior_evidence_id"] == value["evidence_ref"]
    assert receipt["method"]["sources"][0]["purpose"] == "额度上限"
    assert run(consumer) == result and budget.reads == 1
    assert d.handle(consumer["env"])[1] == 409
    budget.allowed = False
    assert d.handle(**consumer)[1] == 403
    budget.allowed = True
    assert run(consumer) == result


@pytest.mark.parametrize("change", ["run", "user", "app", "review", "missing", "purpose", "shape", "denied"])
def test_wrong_source_never_falls_back(budget, change):
    result = run(budget.call("balance"))
    ask = budget.call("evaluate", [result["evidence_ref"]])
    if change == "run":
        ask["step"]["run_id"] = "another"
    if change == "user":
        ask["env"]["principal_context"]["user_id"] = "alice2"
    if change == "app":
        ask["env"]["principal_context"]["application_id"] = "another"
    if change == "review":
        budget.batch = "other"
    if change == "missing":
        ask["step"]["evidence"] = []
    if change == "purpose":
        budget.outputs["balance"]["shape"]["role"] = "other"
    if change == "shape":
        budget.outputs["balance"]["shape"]["unit"] = "USD"
    if change == "denied":
        budget.allowed = False
    response, code = d.handle(**ask)
    assert code in (403, 409, 422) and response["data"] is None and budget.reads == 1


def test_formal_calculation_port_and_upstream_readiness(budget):
    ports = c2_inproc.configured()
    original = ports.metric_workbench.metric_task
    operation = dict(schema_version=2, operation="POSITIVE_DIFFERENCE", operands=["plan", "used"],
                     scale=2, missing="UNKNOWN")

    def derived(*args):
        return dict(original(*args), mode="QUANTITY", calculation=operation)

    ports.metric_workbench.metric_task = derived
    assert d.handle(**budget.call("balance"))[1] == 422 and not budget.reads

    def read(token, request):
        task = derived(token, {}, request.call_id)
        scope = dict(unit="CNY", grain="department", snapshot=task["batch"],
                     key=task["result_key"], window=task["requested"])
        parts = {name: dict(value=value, evidence_ref=name, scope=scope, role=name)
                 for name, value in (("plan", "100.00"), ("used", "20.00"))}
        return SimpleNamespace(scope=scope, contributions=parts, request_digest=request.request_digest,
                               evidence_ref="verified-balance", metric=task["metric"], review_ref="r1", complete=True)

    ports.verified_contributions = read
    value = run(budget.call("balance"))
    assert value["data"]["value"] == "80.00"
    assert run(budget.call("evaluate", [value["evidence_ref"]]))["data"]["outcome"] == "SATISFIED"
    operation["operands"].reverse()
    assert run(budget.call("balance"))["data"]["value"] == "0.00"


def test_paths_distinct_contributions_and_no_early_rounding():
    scope = dict(unit="kg", grain="order", snapshot="v1", key="x", window="Q1")
    calc = dict(schema_version=2, operation="SUM_PATH_PRODUCTS", operands=["root", "usage", "loss"],
                scale=2, missing="UNKNOWN")
    parts = {k: dict(role=k, scope=scope.copy(), evidence_ref=k) for k in calc["operands"]}
    parts["root"].update(value="1", paths=[["a", "b"], ["a", "c"]])
    parts["usage"]["rows"] = dict(a="1", b="0.005", c="0.005")
    parts["loss"]["rows"] = dict(a="0.1", b="0", c="0")
    assert quantity_results.calculate(calc, scope, parts)["value"] == "0.01"
    for paths in ([], [["a", "b"], ["a", "b"]], [["a", "a"]], [["a", "b"]], [["other"]]):
        broken = dict(parts, root=dict(parts["root"], paths=paths))
        with pytest.raises(DeError):
            quantity_results.calculate(calc, scope, broken)
    parts["usage"]["scope"]["key"] = "other"
    with pytest.raises(DeError):
        quantity_results.calculate(calc, scope, parts)


def test_result_tampering_and_execution_timeout(budget, monkeypatch):
    from app import b2_execution
    from app.fg_json_store import loads_json

    source = budget.call("balance")
    result = run(source)
    record = store.get_task(result["task_id"])
    result["data"]["value"] = "88.00"
    store.save_task(result["task_id"], loads_json(record["envelope"]), "SUCCESS",
                    result["execution_id"], record["created_at"], None, result)
    assert d.handle(**budget.call("evaluate", [result["evidence_ref"]]))[1] == 409
    times = iter([0, 40])
    monkeypatch.setattr(b2_execution, "monotonic", lambda: next(times))
    assert d.handle(**budget.call("balance"))[1] == 504


def test_evidence_read_denied_even_when_execution_is_allowed(budget, monkeypatch):
    ref = run(budget.call("balance"))["evidence_ref"]
    def decide(principal, resource, action, context):
        return {"decision": "DENY" if action == "evidence.read" else "ALLOW"}
    monkeypatch.setattr(resolver, "g1", lambda: SimpleNamespace(decide=decide))
    assert d.handle(**budget.call("evaluate", [ref]))[1] == 403
    assert budget.reads == 1


def test_empty_replays_without_becoming_a_value(budget):
    budget.value = None
    source = budget.call("balance")
    result = run(source)
    assert result["status"] == "EMPTY" and result["data"]["value"] is None
    assert run(source) == result
    assert d.handle(**budget.call("evaluate", [result["evidence_ref"]]))[1] == 409
    assert budget.reads == 1
