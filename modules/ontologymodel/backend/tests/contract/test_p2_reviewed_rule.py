"""P2: verify the ABC publication contract against D's input binding, using offline ports."""

import pytest

from backend.tests.contract.test_metric_sources import (
    api, engine, metrics, orders, published, release, storage, supply, support,
)
from backend.tests.contract.test_p61_rule_workbench import clause, post
from backend.tests.contract.test_p62_rule_publication import release as publish_rule
from cognitive_platform.domains.b_cognition.b2_model import B2Error


@pytest.mark.parametrize("published", [support], indirect=True)
def test_purchase_rule_selects_one_line_and_never_accepts_the_metric_value(orders, engine):
    pytest.importorskip("jsonschema", reason="D contract dependency unavailable")
    from ontoexec.app import b2_execution

    p = orders
    p.wb.program_support = engine
    wb = p.providers.rule_workbench
    wb.support = b2_execution
    base = release(p, p.form, "quantity")
    ref = p.wb.metric_task("m:alice", base, "describe")["metric"]
    bindings = {"d0": "plant", "d1": "item", "d2": "po"}
    test = dict(op="GE", left=dict(source="METRIC", reference=ref, bindings=bindings),
                right=dict(source="VALUE", datatype="decimal", unit="EA", scale=4, value="30.0000"))
    form = clause(p.form["subject"], test)
    form.update(name="采购行达到批量复核线", constraint="SOFT",
                inputs=[dict(name=name, datatype="string") for name in bindings.values()])
    rule = publish_rule(p, form, "threshold")["base"]
    saved = post(p, "read", rule)["form"]["groups"][0]["test"]
    assert saved["left"]["bindings"] == bindings and saved["left"]["reference"] == ref
    assert saved["right"]["scale"] == 4

    def read(bound):
        rows, receipt = p.wb.read_window("m:alice", base, bound["request"], bound["query_digest"])
        assert receipt
        return engine.evaluate(bound, rows)["value"]

    for po, quantity, expected in (("PO-01", "20.0000", "UNSATISFIED"), ("PO-02", "30.0000", "SATISFIED"),
                                   ("PO-03", "35.0000", "SATISFIED"), ("PO-9999", None, "UNKNOWN")):
        inputs = dict(plant="P-N", item="M002", po=po)
        task = wb.rule_task("m:alice", rule, inputs, po)
        operand = task["expression"]["decision"][0]["left"]
        bound = engine.bound_metric(task, operand, task["inputs"])
        assert read(bound) == quantity
        result, _ = b2_execution.judge(task, read)
        assert result["outcome"] == expected
    for invalid in (dict(plant="P-N", item="M002"), dict(inputs, quantity=30)):
        with pytest.raises(B2Error, match="INVALID_BINDING"):
            wb.rule_task("m:alice", rule, invalid, "invalid")
