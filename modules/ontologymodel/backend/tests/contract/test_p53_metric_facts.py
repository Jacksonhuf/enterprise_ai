"""ABC FACTS publication, review and downstream admission with isolated dependencies."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from backend.tests.contract.test_p52_metric_publication import (
    api, metrics, post, published, selector, storage, supply,
)
from backend.tests.integration.p53_fact_mysql import form_for
from cognitive_platform.domains.b_cognition.b2_model import MetricFactSet, MetricResourceRef
from cognitive_platform.domains.b_cognition.metric_drafts import MetricForm
from cognitive_platform.domains.b_cognition.metric_facts import CollectionProof, FactProof
from cognitive_platform.domains.b_cognition.metric_reviews import canonical, checksum
from cognitive_platform.metric_fact_ports import FactPlans
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_stock as stock


@pytest.fixture
def facts(published, supply):
    p = published
    p.form = form_for("预计可用", supply, p.form["source"]["mapping"])
    p.wb.fact_support = SimpleNamespace(supports=lambda calc: calc["operation"] == "SUM_DIFFERENCE_PLUS_SUM")
    p.wb._drafts.facts_enabled = True
    candidate = p.mappings.read.return_value["candidate"]
    root = "urn:enterprise-cognitive-platform:supply-chain#"
    candidate["items"], candidate["resources"] = [], []
    declarations = []
    _, data, _ = stock.mg.inputs()
    _, sl, _ = stock.mg.proposal(SimpleNamespace(object_id=stock.mg.METRICS[1]), data)
    for table, model, fields in [
        ("balance", "Inventory", [("on_hand", "inventory_on_hand"), ("reserved", "inventory_reserved")]),
        ("incoming", "InTransitItem", [("inbound", "in_transit_detail_quantity"), ("due", "expected_arrival")])
    ]:
        candidate["resources"].append(dict(source_id="stock", resource_id=table, revision=1, source_revision=1))
        candidate["items"].append(dict(kind="CLASS", item_id=table, resource_id=table, keys=["id"], iri=root+model))
        resource = MetricResourceRef(source_id="stock", source_revision=1, resource_id=table, resource_revision=1,
                                     mapping_id="result", mapping_revision=1)
        for name, field in fields:
            candidate["items"].append(dict(kind="DATA_PROPERTY", item_id=name, subject=table, column=name, iri=root+field))
            if name != "due":
                item = MetricFactSet(name=name, resource=resource, unit=sl.unit, grain=sl.grain, time_role=sl.date_role,
                                     keys=("id",), dimensions=tuple(a.name for a in sl.arguments))
                declarations.append(CollectionProof(declaration=item, item_id=name, coverage=checksum(name),
                                                   scopes=(name,), count=2, keys_digest="a"*64, content_digest="b"*64))

    captured = datetime.now(UTC)
    def prove(evidence, form, config):
        return FactProof(form_digest=checksum(canonical(form)), requested=sl, config_asset=config.key.asset_id,
                         config_revision=config.revision, config_digest=config.digest, observation="sample",
                         captured_at=captured, valid_until=p.authority.until, snapshot="d"*64,
                         collections=tuple(declarations))

    p.authority.prove = prove
    p.declarations = declarations
    return p


def test_fact_lifecycle_and_downstream_request(facts):
    p = facts
    saved = post(p, "save", p.form, "save")
    assert not saved["issues"] and "publish" in saved["allowed_actions"]
    base = post(p, "publish", selector(saved), "go")["base"]
    assert [k[-1] for k in p.ledger.events] == ["DEFINITION", "FACTS"]
    view = post(p, "read", base)
    assert view["form"] == MetricForm.model_validate(p.form).model_dump(exclude_none=True)
    assert view["executable"] and "scopes" not in str(view)
    task = p.wb.fact_task("m:alice", base, "one")
    req = task["request"]
    plans = FactPlans(p.wb._b2, p.wb.ledger, None)
    ctx = p.wb.ledger.identity.authenticate("m:alice")
    approved = plans.resolve("m:alice", ctx, req)
    assert len(approved.approval.collections) == 3 and approved.approval.review_ref == task["review_ref"]
    with pytest.raises(AuthorizationDenied):
        plans.resolve("m:alice", ctx, req.model_copy(update={"dimensions": ()}))
    p.blocked.add(("workbench", "c2.fact.read"))
    with pytest.raises(AuthorizationDenied):
        p.wb.fact_task("m:alice", base, "other")
    assert post(p, "versions", dict(asset_id=base["asset_id"]))["items"][0]["display_status"] == "EFFECTIVE"


@pytest.mark.parametrize("fault", ["unresolved", "unsupported", "missing", "item", "unit", "coverage", "authorization",
                                   "resource_revision", "key", "observation"])
def test_closed_before_activation(facts, fault):
    p = facts
    last = p.form["source"]["expression"]["right"]
    if fault == "unresolved":
        last["where"]["field"] = {"unresolved": "在途状态"}
    if fault == "unsupported":
        last["op"] = "MAX"
    if fault == "missing":
        p.wb.fact_support = None
    if fault == "item":
        p.declarations[2] = p.declarations[2].model_copy(update={"item_id": "due"})
    if fault == "unit":
        item = p.declarations[0]
        p.declarations[0] = item.model_copy(update={"declaration": item.declaration.model_copy(update={"unit": "kg"})})
    if fault in ("key", "resource_revision"):
        part = p.declarations[0]
        source = part.declaration
        changed = ({"keys": ("unknown",)} if fault == "key" else
                   {"resource": source.resource.model_copy(update={"resource_revision": 2})})
        p.declarations[0] = part.model_copy(update={"declaration": source.model_copy(update=changed)})
    if fault == "observation":
        prove = p.authority.prove
        def changed_time(*args):
            proof = prove(*args)
            sl = proof.requested.model_copy(update={"observed_at": None})
            return proof.model_copy(update={"requested": sl})
        p.authority.prove = changed_time
    if fault == "coverage":
        p.authority.live = False
    if fault == "authorization":
        p.blocked.add(("alice", "c2.fact.read"))
    saved = post(p, "save", p.form, "draft")
    post(p, "publish", selector(saved), "go", 403 if fault == "authorization" else 422)
    assert not post(p, "search", dict(domain=p.form["domain"]))["items"]
    assert not any(key[-1] == "FACTS" for key in p.ledger.events)
