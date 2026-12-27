"""Public publication, controlled collection and exact child review regressions."""

from types import SimpleNamespace

import pytest

from backend.tests.contract.test_p51_metric_workbench import api, metrics, storage, supply
from backend.tests.contract.test_p52_metric_publication import published, selector
from backend.tests.contract.test_p61_rule_workbench import clause, post
from backend.tests.contract.test_p62_rule_publication import basic, release
from cognitive_platform.domains.c_resources.rule_collections import digest
from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError


pytestmark = pytest.mark.parametrize("published", [SimpleNamespace(supports_rule=lambda expr, deps: True)], indirect=True)


class Rows:
    rows = [dict(key={"id": "a"}, values={})]
    complete = True

    def plan(self, evidence, form, deps):
        return dict(source_ref="test-source", snapshot=digest("snapshot"), context=digest("scope"),
                    keys={form.subject.iri: ["id"]}, content=digest(self.rows), count=len(self.rows), parameters={})

    def read(self, evidence, binding, call_id):
        return dict(rows=self.rows, complete=self.complete, call_id=call_id, evidence_ref="receipt",
                    binding_digest=digest(binding))


def test_exact_child_and_reviewed_count(published):
    p = published
    child = release(p, basic(p))
    ref = dict(kind="RULE", object_id=child["object_id"], revision=1, digest=child["base"]["digest"])
    form = basic(p)
    group = form["groups"][0]
    group.update(mode="COUNT", count=1, count_op="EQ")
    form.update(name="报销记录", combination=dict(op="AND", args=[dict(op="GROUP", id=k) for k in ("C1", "C2")]))
    form["groups"].append(dict(id="C2", quantifier="ALL", test=dict(op="RULE", reference=ref,
                            expected="SATISFIED", bindings={"cost": "cost"})))
    wb = p.providers.rule_workbench
    wb.rows = Rows()
    parent = release(p, form, "parent")
    base = parent["base"]
    task = wb.rule_task("m:alice", base, dict(cost=21), "task")
    assert task["metrics"]["RULE:" + ref["object_id"]]["base"] == child["base"]
    binding = task["metrics"][":plan"]["pins"]["binding"]
    assert wb.read_collection("m:alice", binding, "call") == (wb.rows.rows, "receipt")
    wb.rows.complete = False
    with pytest.raises(AuthorizationDenied):
        wb.read_collection("m:alice", binding, "call")
    wb.rows.complete = True
    wb.rows.rows = []
    with pytest.raises(AuthorizationDenied):
        wb.read_collection("m:alice", binding, "call")
    with pytest.raises(InternalCallError):
        wb.rule_task("m:alice", base, dict(cost=21), "next")
    wb.rows.rows = Rows.rows
    newer = dict(basic(p), base=child["base"])
    newer["groups"][0]["test"]["op"] = "GT"
    release(p, newer, "edit")
    with pytest.raises(InternalCallError):
        wb.rule_task("m:alice", base, dict(cost=21), "old")


@pytest.mark.parametrize("example", ["bom-validity", "cr03"])
def test_prototype_placeholders_are_not_approved(published, supply, example):
    from backend.tests.contract.test_p61_rule_workbench import ref, SC

    if example == "bom-validity":
        test = dict(op="EQ", left=dict(source="FIELD", unresolved="headerStatus12"),
                    right=dict(source="VALUE", datatype="string", value="RELEASED"))
        form = clause(ref(supply, SC + "BOMHeader"), test, mode="COUNT", count=1, count_op="EQ")
        issue = "UNRESOLVED_FIELD"
    else:
        test = dict(op="EQ", left=dict(source="FIELD", field=ref(supply, SC + "approval_status", "DATATYPE_PROPERTY"),
                                        quantifier="ANY"),
                    right=dict(source="VALUE", datatype="string", value="APPROVED"))
        form = clause(ref(supply, SC + "AlternativeItem"), test)
        issue = None
    doc = post(published, "save", form, example)
    assert [e["code"] for e in doc["issues"]] == ([issue] if issue else [])
    post(published, "publish", selector(doc), "release", status=422)
    assert not published.ledger.events
    assert post(published, "read", dict(draft_id=doc["draft_id"]))["display_status"] == "PENDING"
