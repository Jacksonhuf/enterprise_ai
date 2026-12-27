"""Opt-in cross-module SC-04/05 acceptance. Uses isolated fixtures, no authority over live facts."""

from decimal import Decimal

import pytest

from app import b2_execution, metric_facts, quantity_results
from app.errors import DeError
from test_metric_facts import sample
from test_p63_rule_groups import plan, predicate, row, run
from backend.tests.fixtures.p72_methods import confirm, supply
from cognitive_platform.domains.b_cognition import method_drafts as md
from cognitive_platform.domains.b_cognition.drafts import DraftError
from scripts.initialization.supply_chain import local_02_supply as sc
from scripts.initialization.supply_chain.business_data.seed import build_rows


def path_input(scope, request, lines, paths):
    def column(role, **data):
        return dict(scope=scope, role=role, evidence_ref="fixture-" + role, **data)

    keys = {key for path in paths for key in path}
    assert all(lines[key]["unit"] == scope["unit"] for key in keys)
    return dict(quantity=column("quantity", paths=paths, value=str(request["quantity"])),
                usage=column("usage", rows={k: str(lines[k]["quantity_per"]) for k in keys}),
                loss=column("loss", rows={k: str(lines[k]["scrap_rate"]) for k in keys}))


@pytest.mark.parametrize("branch", ["skip", "missing", "denied", "control"])
def test_six_steps(branch):
    _, data, values = sc.mg.inputs()
    _, _, definitions = sc.definitions(data, values)
    seed = definitions["readiness-method"]
    rows = build_rows(dict(instant=sc.READ["observation"]))
    request = data["scenarios/scenarios"]["SC-04"]
    expected = data["scenarios/independent-oracle"]["SC-04"]
    body = supply("fixture", seed.references)
    form = md.Form.model_validate(confirm(body, lambda b: md.inspect(md.Form.model_validate(b))))
    six = form.compile()
    assert [s.id for s in six.steps] == data["scenarios/independent-oracle"]["SC-05"]["local_steps"]
    assert len(six.references) == 10
    with pytest.raises(DraftError):
        md.step_contract(form, "S01", "demand", lambda *_: pytest.fail("unapproved path source"))

    def calc(name):
        return definitions[name].calculation.model_dump(mode="json")

    # S01. Explicit fixture paths, checked against the independent oracle. No production traversal.
    paths = {"M002": [["BL-02"]], "M003": [["BL-01", "BL-04"]], "M004": [["BL-03"], ["BL-01", "BL-05"]]}
    lines = {r["bom_line_id"]: r for r in rows["bom_items"]}
    scopes = {uid: dict(unit=request["unit"], key=(uid, request["plant"]), grain="item-plant",
                        window=request["at"], snapshot=sc.BATCH) for uid in paths}
    demand = {uid: quantity_results.calculate(calc("bom-demand"), scopes[uid],
              path_input(scopes[uid], request, lines, chain)) for uid, chain in paths.items()}
    assert {k: Decimal(v["value"]) for k, v in demand.items()} == expected["leaves"]
    assert [Decimal(r["value"]) for r in demand["M004"]["lines"]] == [60, 60]

    # S02. Approved-filter equivalent in this fixture only.
    scope = scopes["M002"]
    stamp = sc.READ["observation"].replace("T", " ").removesuffix("Z")
    stock = [r for r in rows["inventory"] if (r["item_id"], r["plant_id"]) == scope["key"]
             and r["last_updated"] == stamp]
    arrivals = [r["quantity"] for r in rows["inventory_inbound"] if (r["item_id"], r["plant_id"]) == scope["key"]
                and r["status"] in ("SHIPPED", "CONFIRMED") and r["expected_arrival_date"] <= scope["window"]
                and r["observed_at"] == stamp]
    measures = [[r[field] for r in stock] for field in ("on_hand_qty", "reserved_qty")] + [arrivals]
    available_task, observed = sample(measures, names=calc("projected-availability")["operands"])
    available_task["calculation"] = calc("projected-availability")
    available = metric_facts.calculate(available_task, observed)
    assert available == "160.0000"

    # S03. Only an independently covered leaf is eligible. Missing rows on other leaves stay unknown.
    assert six.steps[2].prerequisites == ("S01", "S02")
    required = demand["M002"]["value"]
    gap = quantity_results.calculate(calc("shortfall"), scope, {
        name: dict(role=name, evidence_ref=ref, scope=scope, value=value) for name, ref, value in
        [("demand", "fixture-s01", required), ("available", "fixture-s02", available)]})
    assert Decimal(gap["value"]) == expected["short"]["M002"]
    # The initialized rule contains an unbound external applicability fact. Do not override it.
    expr = definitions["stock-sufficient"].expression.model_dump(mode="json")
    assert not b2_execution.supports_rule(expr, {})
    assert seed.steps[4].prerequisites == ("S03",)
    assert six.steps[4].prerequisites == ("S04",)
    assert md.model.method_scope(six, ("S06",))[0] == {"main", "S01", "S02", "S03", "S06"}
    if branch == "skip":
        return

    # S04. Four independent gates. Control provides an explicitly isolated net, never a missing row as zero.
    alt = next(r for r in rows["bom_alternatives"] if r["alternative_id"] == expected["conditional_candidate"])
    cert = next(r for r in rows["quality_certifications"] if r["cert_id"] == "CERT-01")
    contract = next(r for r in rows["customer_contracts"] if r["contract_version_id"] == "CV-01")
    order = next(r for r in rows["customer_orders"] if r["order_id"] == "SO-001")
    qualification = next(r for r in rows["item_suppliers"] if r["qualification_id"] == cert["qualification_id"])
    alt_key = alt["alternate_item_id"], request["plant"]
    assert not any((r["item_id"], r["plant_id"]) == alt_key and r["expected_arrival_date"] <= scope["window"]
                   for r in rows["inventory_inbound"])
    net = [] if branch == "missing" else [r["on_hand_qty"] - r["reserved_qty"] for r in rows["inventory"]
                                          if (r["item_id"], r["plant_id"]) == alt_key and r["last_updated"] == stamp]
    conv, observed = sample([net, [alt["substitution_ratio"]]], names=calc("alt-equivalent")["operands"])
    conv["calculation"] = calc("alt-equivalent")
    observed.collections[1].rows[0].unit = "1"
    amount = metric_facts.calculate(conv, observed)
    assert amount == (None if branch == "missing" else "24.0000")
    test = dict(op="GE", left=dict(source="METRIC", reference=dict(object_id="converted")),
                right=dict(source="VALUE", datatype="decimal", value=gap["value"]))
    gates = plan("Alternative", [predicate("approved", True, datatype="boolean"), test,
                                predicate("certificate", True, datatype="boolean"),
                                predicate("contract", True, datatype="boolean")])
    gates["metrics"]["converted"] = dict(metric=dict(object_id="converted"))
    facts = row(alt["alternative_id"], approved=alt["status"] == "APPROVED" and alt["plant_id"] == scope["key"][1]
                and alt["effective_from"] <= scope["window"] < alt["effective_to"]
                and alt["bom_line_id"] == demand["M002"]["lines"][0]["path"][-1],
                certificate=(qualification["item_id"], qualification["plant_id"]) == alt_key
                and qualification["status"] == cert["status"] == "APPROVED" and cert["purpose"] == "SUBSTITUTION"
                and all(x["valid_from"] <= scope["window"] < x["valid_to"] for x in (qualification, cert)),
                contract=branch != "denied" and contract["status"] == "EFFECTIVE"
                and all(contract[k] == order[k] for k in ("customer_id", "plant_id", "item_id"))
                and contract["allows_substitution"] == 1 and contract["valid_from"] <= request["at"] < contract["valid_to"])
    verdict, proof = run(gates, [facts], lambda m: amount)
    assert len(proof) == 4 and verdict["outcome"] == {
        "missing": "UNKNOWN", "denied": "UNSATISFIED", "control": "SATISFIED"}[branch]
    # S05/S06. The host may present eligible alternatives. Never allocate, select or write here.
    eligible = [facts["key"]] if verdict["outcome"] == "SATISFIED" else []
    assert bool(eligible) == (branch == "control")
    assert md.inspect(form)["steps"][-1]["optional"] == ["S04", "S05"]
    assert gap["value"] == "20.0000"
