"""Published B3.2, B2, A4, delegated authorization, D execution and evidence in isolated stores."""

from types import SimpleNamespace

import pytest

from app import b2_execution, metric_program, store

from test_d2_program import (DATES, api, clause, host, metrics, post, publish, published, release,
                             repair, selector, storage, supply)
from backend.tests.fixtures.p72_methods import confirm, form, output, prior, step
from cognitive_platform.domains.a_assets.a4_model import ContextReference, ExactReference, KnowledgeQuery

support = SimpleNamespace(supports_rule=b2_execution.supports_rule, program_support=metric_program, methods=True)
pytestmark = pytest.mark.parametrize("published", [support], indirect=True)


def method(p, op, body, key=None):
    headers = {"Authorization": "Bearer alice"}
    if key:
        headers["Idempotency-Key"] = key
    res = p.client.post("/api/b3/workbench/methods/" + op, json=body, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()


def publish_method(p, steps, targets):
    body = form("orders", "质量复核", "按正式规则确定是否进入复核", "按业务范围分别核对", steps)
    body["references"] = []
    for s, target in zip(steps, targets, strict=True):
        ref_id = "ref" + s["id"]
        body["references"].append(dict(ref_id=ref_id, position=s["id"], target=target, usage="DETERMINISTIC",
                                       purpose=s["name"]))
        s["method"][-1]["result"]["ref_id"] = ref_id
        s["method"].append(dict(ref_id=ref_id))
    ready = confirm(body, lambda data: method(p, "check", data))
    assert not method(p, "check", ready)["issues"]
    binding = ready["content"]["steps"][-1]["method"][0]["prior"]["row_bindings"]
    binding["d0"] = "end"
    assert "INVALID_ROW_BINDING" in {issue["code"] for issue in method(p, "check", ready)["issues"]}
    binding["d0"] = "park"
    doc = method(p, "save", ready, "method")
    return method(p, "publish", dict(selector(doc), kind="B32_METHOD"), "publish-method")["base"]


@pytest.fixture
def path(repair, host):
    p = repair
    base = publish(p, p.facts, "facts")
    metric = post(p, "read", base)["binding"]["metric"]
    test = dict(op="GE", left=dict(source="METRIC", reference=metric,
                                  bindings=dict(start="start", end="end", d0="park")),
                right=dict(source="VALUE", datatype="decimal", value="90.00", unit="%", scale=2))
    inputs = [dict(name=k, datatype="date") for k in DATES] + [dict(name="park", datatype="string")]
    gate = release(p, dict(clause(p.facts["subject"], test), name="按时门槛", inputs=inputs), "gate")["base"]
    args = dict(DATES, park="甲")
    task = p.providers.rule_workbench.rule_task("m:alice", gate, args, "verify")
    steps = [
        step("rate", "计算按时率", "按园区统计", output("rates", "按时率", unit="%")),
        step("check", "判断门槛", prior("rate", "rates", "园区按时率", unit="%", row_bindings={"d0": "park"}),
             output("verdict", "门槛结论")),
        step("review", "复核", prior("rate", "rates", "原始指标", unit="%", row_bindings={"d0": "park"}),
             output("decision", "复核结论"), necessity="CONDITIONAL",
             condition=[prior("check", "verdict", "需要复核", expected_outcome="UNSATISFIED")])]
    method_base = publish_method(p, steps, [metric, task["rule"], task["rule"]])
    p.method_base = method_base
    p.rule_base = gate

    def call(name, evidence=(), ok=True, task_id=None, params=None, run="run", **extra):
        rule = name != "rate"
        asset = gate if rule else base
        choice = dict(base=method_base, run_id=run, step_id=name,
                      result_id={"rate": "rates", "check": "verdict", "review": "decision"}[name],
                      evidence=list(evidence))
        payload = dict(inputs=params or args) if rule else dict(parameters=params or DATES, dimensions=["d0"], **extra)
        result, status = host(p.providers, p.reader, "m:alice", "BASIC_RULE" if rule else "BASIC_METRIC",
                              dict(asset_id=asset["asset_id"], asset_version="1"), payload,
                              step=choice, task_id=task_id)
        assert (status == 200) == ok, result
        return result
    p.call = call
    return p


def test_keyed_result_rule_condition_and_replay(path):
    p = path
    base = p.method_base
    reference = ContextReference(base["asset_id"], ExactReference(
        str(base["revision"]), base["digest"], base["lifecycle_revision"]), steps=("check",))
    bundle = p.providers.a4.get_context_bundle("m:alice", KnowledgeQuery((reference,), depth=0))
    body = next(i["professional"]["definition"] for i in bundle["contents"]
                if i["reference"]["asset_id"] == base["asset_id"])
    assert [s["id"] for s in body["steps"]] == ["rate", "check"]
    rule_ref = ContextReference(p.rule_base["asset_id"])
    rule_bundle = p.providers.a4.get_context_bundle("m:alice", KnowledgeQuery((rule_ref,), depth=0))
    contract = rule_bundle["contents"][0]["professional"]["rule_contract"]
    assert "UNKNOWN" in contract["outcomes"]
    outputs = p.providers.method_workbench.step_outputs("m:alice", base, "check")
    assert outputs["results"] == [dict(result_id="verdict", name="门槛结论", bound=True)]
    rates = p.call("rate")["evidence_ref"]
    low = p.call("check", [rates])
    assert low["data"]["outcome"] == "UNSATISFIED"
    high = p.call("check", [rates], params=dict(DATES, park="乙"))
    assert high["data"]["outcome"] == "SATISFIED"
    skipped = p.call("review", [high["evidence_ref"], rates], params=dict(DATES, park="乙"), ok=False)
    assert skipped["error"]["detail"]["reason"] == "NOT_TRIGGERED"
    p.call("review", [low["evidence_ref"], rates], params=dict(DATES, park="乙"), ok=False)
    refs = [low["evidence_ref"], rates]
    decision = p.call("review", refs, task_id="verified-review")
    assert p.call("review", refs, task_id="verified-review") == decision
    evidence = store.get_evidence(decision["evidence_ref"])["upstream"]["receipt"]
    assert evidence["dependencies"][0]["prior_evidence_id"] == rates
    assert evidence["method"]["sources"][0]["outcome"] == "UNSATISFIED"
    p.authority.live = False
    p.call("review", refs, task_id="verified-review", ok=False)
    assert len(p.reads) == 1


def test_no_substitute_for_wrong_period_run_or_key(path):
    p = path
    ref = p.call("rate")["evidence_ref"]
    p.call("check", [ref], params=dict(DATES, park="丙"), ok=False)
    p.call("check", [ref], params=dict(DATES, park="甲", start="2026-06-02"), ok=False)
    p.call("check", [ref], run="other", ok=False)
    p.call("review", [ref], ok=False)
    assert len(p.reads) == 1
    low = p.call("check", [ref])
    other = p.call("rate")["evidence_ref"]
    p.call("review", [low["evidence_ref"], other], ok=False)
    assert len(p.reads) == 2
