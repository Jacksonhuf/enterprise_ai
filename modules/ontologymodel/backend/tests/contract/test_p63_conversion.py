"""Two approved sets with one dimensionless conversion factor, using an isolated A5 fixture."""

from types import SimpleNamespace

import pytest

from backend.tests.contract.test_p53_metric_facts import api, facts, metrics, post, published, selector, storage, supply
from cognitive_platform.domains.c_resources.c2_fact_evidence import verify_fact_plan
from cognitive_platform.metric_fact_ports import FactPlans


@pytest.mark.parametrize("copies", [0, 1, 2])
def test_conversion_requires_exactly_one_factor(facts, copies):
    p = facts
    p.wb.fact_support = SimpleNamespace(supports=lambda calc: calc["operation"] == "CONVERT_NET")
    root = "urn:enterprise-cognitive-platform:supply-chain#"
    subject = p.form["subject"]

    def ref(name, kind="CLASS"):
        return dict(subject, iri=root + name, kind=kind)

    p.form.update(name="折算量", definition="指定数量与唯一换算系数的乘积", subject=ref("AlternativeItem"))
    source = p.form["source"]
    quantity = source["expression"]["left"]["left"]
    quantity["field"]["steps"] = [
        dict(relation=ref("alt_item_ref", "OBJECT_PROPERTY"), target=ref("Item"), direction="OUTGOING"),
        dict(relation=ref("inventory_item_ref", "OBJECT_PROPERTY"), target=subject, direction="INCOMING")]
    ratio = dict(id="ratio", op="SUM", unit="1", collection="INDEPENDENT",
                 field=dict(field=ref("substitution_ratio", "DATATYPE_PROPERTY")))
    source["expression"] = dict(op="MUL", left=quantity, right=ratio)
    candidate = p.mappings.read.return_value["candidate"]
    candidate["items"].extend([
        dict(kind="CLASS", item_id="alt", resource_id="alt", keys=["id"], iri=root+"AlternativeItem"),
        dict(kind="DATA_PROPERTY", item_id="ratio", subject="alt", column="ratio", iri=root+"substitution_ratio")])
    candidate["resources"].append(dict(source_id="stock", resource_id="alt", revision=1, source_revision=1))
    part = p.declarations[1]
    item = part.declaration
    resource = item.resource.model_copy(update={"resource_id": "alt"})
    declaration = item.model_copy(update=dict(resource=resource, unit="1", name="ratio"))
    p.declarations[1:] = [part.model_copy(update=dict(item_id="ratio", count=copies, declaration=declaration))]
    saved = post(p, "save", p.form, "save")
    assert not saved["issues"]
    if copies != 1:
        post(p, "publish", selector(saved), "go", status=422)
        return
    base = post(p, "publish", selector(saved), "go")["base"]
    task = p.wb.metric_task("m:alice", base, "one")
    assert task["calculation"]["operation"] == "CONVERT_NET"
    plans = FactPlans(p.wb._b2, p.wb.ledger, None)
    approved = plans.resolve("m:alice", p.wb.ledger.identity.authenticate("m:alice"), task["request"])
    assert approved.approval.factor == "ratio"
    verify_fact_plan(task["request"], approved.approval)
