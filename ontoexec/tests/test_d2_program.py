"""D special II: independent repair tickets first, then supply-chain controls. No real components."""

from datetime import date
from types import SimpleNamespace

import pytest

from app import asset_resolver, b2_execution, c2_inproc, formal_execution, metric_program
from app.fg_context import authorization

from test_d1_abc import host
from backend.tests.contract.test_p2_b1_browser import PREFIX, load_package
from backend.tests.contract.test_p2_b1_references import activate, field, ref
from backend.tests.contract.test_p52_metric_publication import (
    api, metrics, post, published, selector, storage, MetricSlice, canonical, checksum, digest,
)
from backend.tests.contract.test_p62_rule_publication import clause, release
from backend.tests.contract.test_p3_term_workbench import post as term_post
from cognitive_platform.domains.a_assets.a4_model import (
    ContextLevel, ConsumerContextQuery, ContextQuery, ContextReference, ExactReference,
)
from cognitive_platform.domains.b_cognition.metric_program import Part, WindowProof, MetricResourceRef

DATES = dict(start="2026-06-01", end="2026-07-01")
support = SimpleNamespace(supports_rule=b2_execution.supports_rule, program_support=metric_program)
pytestmark = pytest.mark.parametrize("published", [support], indirect=True)


@pytest.fixture
def supply(api):
    ttl = PREFIX + """@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:Ticket a owl:Class ; rdfs:label "报修单"@zh .
"""
    for name, dtype in [("ticket", "string"), ("park", "string"), ("due", "date"), ("onTime", "boolean")]:
        ttl += (f"ex:{name} a owl:DatatypeProperty, owl:FunctionalProperty "
                f"; rdfs:domain ex:Ticket ; rdfs:range xsd:{dtype} .\n")
    model = load_package(api, ttl)
    activate(api, model)
    return model


@pytest.fixture
def repair(published, supply, host):
    p = published
    fields = {"source.expression.left.left.field": "ticket", "source.expression.left.right.field": "ticket",
              "source.expression.left.left.where.field": "onTime",
              "source.date_field": "due", "source.dimensions.0": "park"}
    items = p.mappings.read.return_value["candidate"]["items"]
    items[0]["iri"] = "urn:test:Ticket"
    for item in items[1:]:
        item.update(iri="urn:test:" + item["column"], item_id=item["column"])
    for name in set(fields.values()):
        items.append(dict(kind="DATA_PROPERTY", iri="urn:test:" + name, item_id=name, subject="result", column=name))
    facts = [dict(result_id=i, ticket=f"T{i}", park="甲" if i < 2 else "乙", due=f"2026-06-{i+1:02d}", onTime=i != 1)
             for i in range(10)]
    facts.append(dict(facts[0], result_id=10))
    results = [dict(result_id=i, plant_id=park, qualified_count=a, eligible_count=b,
                    value=value, period_start=f"2026-06-{i+1:02d}")
               for i, (park, a, b, value) in enumerate([("甲", 1, 1, "100.00"), ("甲", 0, 1, "0.00")] +
                                                      [("乙", 1, 1, "100.00")] * 8)]
    p.rows = {"tickets": facts, "daily": results}
    p.complete = True
    p.reads = []

    def read(token, request):
        p.reads.append(request)
        return dict(request_digest=request.request_digest, complete=p.complete,
                    batch=getattr(p, "batch", request.batch), observation=request.observation,
                    collections={request.batch: p.rows[request.batch]})

    p.authority.read = read
    p.authority.record = lambda t, r, rec: dict(rec, evidence_ref="proof")

    def prove(token, form, config):
        mode = form.source.mode
        batch = "tickets" if mode == "FACTS" else "daily"
        resource = MetricResourceRef(source_id="results", resource_id="orders", source_revision=1,
                                     resource_revision=1, mapping_id="result", mapping_revision=1)
        part = Part(name=batch, resource=resource, keys=("result_id",), count=len(p.rows[batch]),
                    fields=fields if mode == "FACTS" else {}, scopes=("parks",), coverage="e"*64,
                    content_digest=digest(p.rows[batch]))
        return WindowProof(form_digest=checksum(canonical(form)), mode=mode, observation="june", batch=batch,
                           period="DAY" if mode == "RESULT" else "WHOLE", disjoint=mode == "RESULT", labels={"d0": "园区"},
                           config_asset=config.key.asset_id, config_revision=config.revision, config_digest=config.digest,
                           requested=MetricSlice(date_role="DUE", grain="day", unit="%",
                                                 start=date(2026, 6, 1), end=date(2026, 7, 1)),
                           collections=(part,), groups=((), ("d0",)), filters=("d0",), valid_until=p.authority.until)
    p.authority.prove = prove
    p.form.update(subject=ref(supply, "urn:test:Ticket"), name="报修按时完成率", execution_version=3)
    p.form["source"].update(batch="daily", fixed={}, dimensions=["plant_id"], grain=["plant_id", "period_start"],
                            time_role="DUE")

    def col(name):
        return dict(field=field(supply, name))

    total = dict(op="COUNT_DISTINCT", id="all", field=col("ticket"))
    ratio = dict(op="DIV", left=dict(total, id="ok", where=dict(op="EQ", field=col("onTime"), value=True)), right=total)
    p.facts = dict(p.form, source=dict(mode="FACTS", expression=dict(op="MUL", left=ratio, right=dict(op="NUMBER", value="100")),
                                      dimensions=[col("park")], date_field=col("due"),
                                      mappings=[p.form["source"]["mapping"]]))

    class Reader(asset_resolver.A4AssetResolver):
        def _context(self, evidence, uid, level):
            return p.providers.a4.get_context(evidence, uid, level=ContextLevel(level))

    def run(base, params=DATES, rule=False, ok=True, **kwargs):
        target = dict(asset_id=base["asset_id"], asset_version=str(base["revision"]))
        result, status = host(p.providers, Reader("http://unused.invalid"), "m:alice",
                              "BASIC_RULE" if rule else "BASIC_METRIC", target,
                              dict(inputs=params) if rule else dict(parameters=params, **kwargs))
        assert (status == 200) == ok, result
        return result.get("data")
    p.run, p.reader = run, Reader("http://unused.invalid")
    return p


def publish(p, form, key):
    draft = post(p, "save", form, key)
    assert "publish" in draft["allowed_actions"], post(p, "check", form)
    return post(p, "publish", selector(draft), key + "-pub")["base"]


def test_repairs_both_modes_and_rule(repair):
    p = repair
    base = publish(p, p.facts, "facts")
    for target in (base, publish(p, dict(p.form, name="报修按时完成率对照"), "result")):
        assert p.run(target)["value"] == "90.00"
        assert {r["dimensions"]["d0"]: r["value"] for r in p.run(target, dimensions=["d0"])["rows"]} == {
            "甲": "50.00", "乙": "100.00"}
        assert p.run(target, filters=[dict(property="d0", operator="eq", value="甲")])["value"] == "50.00"
        assert p.run(target, dict(DATES, start="2026-06-02", end="2026-06-03"))["value"] == "0.00"
        assert p.run(target, dict(DATES, start="2026-06-20"))["value"] is None
    assert p.run(base, dict(DATES, start="2026-06-20"))["reason"] == "ZERO_DIVISOR"
    metric = post(p, "read", base)["binding"]["metric"]
    for threshold, outcome in [("90.00", "SATISFIED"), ("95.00", "UNSATISFIED")]:
        test = dict(op="GE", left=dict(source="METRIC", reference=metric, bindings=dict(start="start", end="end")),
                    right=dict(source="VALUE", datatype="decimal", value=threshold, unit="%", scale=2))
        form = dict(clause(p.form["subject"], test), name="按时率" + threshold,
                    inputs=[dict(name=k, datatype="date") for k in DATES])
        rule = release(p, form, "rule" + threshold)["base"]
        assert p.run(rule, rule=True)["outcome"] == outcome
        assert p.run(rule, dict(DATES, end="2026-06-03"), rule=True)["outcome"] == "UNSATISFIED"
        assert p.run(rule, dict(DATES, start="2026-06-03"), rule=True)["outcome"] == "SATISFIED"
        assert p.run(rule, dict(DATES, start="2026-06-20"), rule=True)["outcome"] == "UNKNOWN"
    test["left"]["bindings"]["d0"] = "park"
    form["inputs"].append(dict(name="park", datatype="string"))
    scoped = release(p, dict(form, name="园区门槛"), "park")["base"]
    assert p.run(scoped, dict(DATES, park="甲"), rule=True)["outcome"] == "UNSATISFIED"
    assert p.run(scoped, dict(DATES, park="乙"), rule=True)["outcome"] == "SATISFIED"
    edit = dict(p.facts, base=base)
    edit["source"]["expression"]["left"]["left"]["where"]["value"] = False
    changed = publish(p, edit, "changed")
    assert p.run(changed)["value"] == "10.00"
    p.run(base, ok=False)
    p.run(rule, rule=True, ok=False)


def test_same_definition_two_periods_do_not_share_a_value(repair):
    p = repair
    base = publish(p, p.facts, "facts")
    metric = post(p, "read", base)["binding"]["metric"]
    lhs = dict(source="METRIC", reference=metric, bindings=dict(start="cut", end="end"))
    rhs = dict(source="METRIC", reference=metric, bindings=dict(start="start", end="cut"))
    form = dict(clause(p.form["subject"], dict(op="GT", left=lhs, right=rhs)),
                name="后段按时率较高", inputs=[dict(name=k, datatype="date") for k in ("start", "cut", "end")])
    base = release(p, form, "compare")["base"]
    assert p.run(base, dict(DATES, cut="2026-06-03"), rule=True)["outcome"] == "SATISFIED"
    assert p.run(base, dict(DATES, cut="2026-06-02"), rule=True)["outcome"] == "UNSATISFIED"
    p.run(base, dict(DATES, cut="2026-06-02", value="100.00"), rule=True, ok=False)


def test_authorized_discovery_then_parameter_description(repair, monkeypatch):
    p = repair
    base = publish(p, p.facts, "facts")
    query = dict(subject=p.facts["subject"], domain=p.facts["domain"])
    candidates = term_post(p, "name-candidates", query, user="direct")["items"]
    source, = [item["name_source"] for item in candidates if item["name_source"]["kind"] == "METRIC"]
    draft = term_post(p, "save", dict(query, kind="B2_TERM", name_source=source, aliases=["准时完工率"]),
                      "alias", user="direct")
    term_post(p, "publish", selector(draft), "alias-pub", user="direct")
    monkeypatch.setattr(asset_resolver, "configured", lambda: p.reader)
    class Delegated(str):
        def native_principal(self):
            return dict(user_id="alice", application_id="workbench")

    auth = authorization.set(Delegated("m:alice"))
    token = c2_inproc.evidence_var.set("m:alice")
    c2_inproc.configure(p.providers)
    try:
        chosen, = formal_execution.candidates(name="准时完工率", **query)
        assert [chosen] == formal_execution.candidates(name=p.facts["name"], **query)
        assert chosen["base"] == base
        spec = formal_execution.describe_inputs(chosen, "describe")
        assert spec["groups"] == [[], ["d0"]] and spec["filters"] == ["d0"]
        assert spec["dimensions"]["d0"]["label"] == "园区"
        assert {item["name"] for item in spec["parameters"]} == {"start", "end"}
        assert "source_json" not in str(spec) and not p.reads
        refs = (ContextReference(base["asset_id"], ExactReference("1", base["digest"], base["lifecycle_revision"])),)
        bundle = p.providers.a4.get_context_bundle("m:alice", ConsumerContextQuery(refs))
        assert bundle["contents"][0]["content"]["parameters"] == spec["parameters"]
        assert "source_json" not in str(p.providers.a4.get_context_bundle("m:alice", ContextQuery(refs)))
    finally:
        c2_inproc.reset()
        c2_inproc.evidence_var.reset(token)
        authorization.reset(auth)
    assert p.run(chosen["base"])["value"] == "90.00"


def test_unapproved_or_incomplete(repair):
    p = repair
    base = publish(p, p.facts, "facts")
    p.run(base, dict(DATES, start="2026-05-01"), ok=False)
    p.run(base, dict(DATES, value="99"), ok=False)
    p.run(base, dimensions=["d1"], ok=False)
    p.run(base, filters=[dict(property="d0", operator="eq", value=True)], ok=False)
    p.blocked.add(("workbench", "c2.fact.read"))
    p.run(base, ok=False)
    p.blocked.clear()
    assert not p.reads
    p.complete = False
    p.run(base, ok=False)
    p.complete = True
    p.batch = "wrong"
    p.run(base, ok=False)
    del p.batch
    p.rows["tickets"][0]["onTime"] = False
    p.run(base, ok=False)
    assert len(p.reads) == 3
    p.authority.live = False
    p.run(base, ok=False)
    assert len(p.reads) == 3
