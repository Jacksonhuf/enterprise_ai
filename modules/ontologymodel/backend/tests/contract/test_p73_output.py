from types import SimpleNamespace

import pytest

from backend.tests.fixtures.p72_methods import budget, confirm, supply
from cognitive_platform.domains.b_cognition import method_drafts as md
from cognitive_platform.domains.b_cognition.drafts import DraftError


def reviewed(data):
    def check(value):
        return md.inspect(md.Form.model_validate(value))

    form = md.Form.model_validate(confirm(data, check))
    form.compile()
    return form


def test_names_and_optional_mentions_are_not_execution_bindings():
    for data, step, key in ((budget("finance"), "balance", "available"),
                            (supply("plant"), "S06", "report")):
        with pytest.raises(DraftError, match="BINDING_REQUIRED"):
            md.step_contract(reviewed(data), step, key, lambda *_: pytest.fail("no target"))


def test_prior_extensions_require_real_sources_and_explicit_conditions():
    body = budget("finance")
    body = confirm(body, lambda value: md.inspect(md.Form.model_validate(value)))
    second = body["content"]["steps"][1]
    pick = second["method"][1]["prior"]
    pick["row_bindings"] = {"d0": "department"}
    issues = md.inspect(md.Form.model_validate(body))["issues"]
    assert "INVALID_ROW_BINDING" in {i["code"] for i in issues}
    del pick["row_bindings"]
    pick["expected_outcome"] = "SATISFIED"
    assert "INVALID_TRIGGER" in {i["code"] for i in md.inspect(md.Form.model_validate(body))["issues"]}
    del pick["expected_outcome"]
    second.update(necessity="CONDITIONAL", condition=[dict(text="额度足够")])
    with pytest.raises(DraftError):
        md.step_contract(md.Form.model_validate(body), "evaluate", "note", lambda *_: pytest.fail("not bound"))


def test_only_bound_output_of_selected_method_and_exact_sources():
    data = budget("finance")
    data["references"] = []
    for i, (kind, step) in enumerate(zip(("METRIC", "RULE"), data["content"]["steps"])):
        target = dict(source="B2", kind=kind, object_id=kind.lower(), revision=1, digest=str(i) * 64)
        data["references"].append(dict(ref_id=kind, position=step["id"], target=target, usage="DETERMINISTIC",
                                       purpose=kind))
        step["method"].append(dict(ref_id=kind))
        step["method"][-2]["result"].update(ref_id=kind)

    def resolve(use):
        return SimpleNamespace(asset_id=use.target.object_id, activation_revision=4, target=use.target)

    form = reviewed(data)
    contract = md.step_contract(form, "evaluate", "note", resolve)
    assert contract["output"]["target"]["kind"] == "RULE"
    edge, = contract["sources"]
    assert edge["activation_revision"] == 4 and edge["shape"]["unit"] == "CNY"
    assert edge["purpose"] == "额度上限" and edge["result_id"] == "available"
    with pytest.raises(DraftError):
        md.step_contract(form, "evaluate", "available", resolve)
    with pytest.raises(DraftError):
        md.step_contract(form, "evaluate", "note", lambda r: SimpleNamespace(target=None))
    form.content.steps[0].name = "changed"
    with pytest.raises(DraftError):
        md.step_contract(form, "evaluate", "note", resolve)
