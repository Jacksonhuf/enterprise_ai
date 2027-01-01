"""Regression of the complete candidate, with isolated C1 references and no database access."""
from copy import deepcopy
from decimal import Decimal
import json

import pytest

from scripts.initialization.supply_chain import initialize as init, v2
from scripts.initialization.supply_chain.business_data.extension import SCHEMA
from scripts.initialization.supply_chain.ontology.v1_3 import MEMBER
from scripts.initialization.supply_chain.validation import scenarios
from scripts.initialization.supply_chain.validation.test_foundation import check_graph_forms, check_obda


@pytest.fixture(scope="module")
def bundle():
    return v2.compile_package()


def test_extended_mapping_boundaries(bundle):
    files, manifest, _, graph, mappings, index = bundle
    review = manifest, manifest, files["ontology/" + MEMBER], index, graph, mappings
    for key, group in mappings.items():
        if group["kind"] == "RELATIONAL":
            check_obda(review, key, SCHEMA)
    check_graph_forms(review, SCHEMA)


def test_workbench_scope_and_metric_sources(bundle):
    from cognitive_platform.domains.b_cognition.metric_drafts import MetricForm
    from cognitive_platform.domains.b_cognition.rule_drafts import RuleForm

    files, manifest, _, _, mappings, _ = bundle
    forms = json.loads(files["knowledge/workbench.json"])
    rules = json.loads(files["knowledge/rules.json"])
    metrics = json.loads(files["knowledge/metrics.json"])
    assert (len(forms), len(rules), len(metrics)) == (16, 8, 7)
    assert all(RuleForm.model_validate(body).inputs for body in rules.values())
    for spec in metrics.values():
        table = mappings[spec["group"]]["tables"][spec["table"]]
        form = MetricForm.model_validate(spec["form"])
        assert form.execution_version == 3 and form.subject.iri == table["iri"]
        assert form.subject.digest == manifest["model"]["package_sha256"]
        cols = {field["column"]: field["iri"] for field in table["fields"]}
        if form.source.mode == "RESULT":
            assert form.source.measure in cols and form.source.row_key == [table["key"]]
            assert form.source.dimensions == spec["axes"] and form.source.merge == "NONE"
        else:
            assert [f.field.iri for f in form.source.dimensions] == [cols[k] for k in spec["axes"]]
            assert not form.source.mappings
    assert metrics["available"]["form"]["source"]["expression"]["field"]["field"]["iri"].endswith(
        "#nonnegative_stock_balance")
    assert metrics["outstanding"]["form"]["source"]["expression"]["op"] == "SUB"


def test_p2_integration_paths_and_windows(bundle):
    files, manifest, data, _, mappings, _ = bundle
    assert (manifest["version"], manifest["model"]["version"], manifest["batch"]) == (
        "2.0.0", "1.3.0", "t04-sc-p2-mixed-v2")
    assert len(json.loads(files["metadata/resources.json"])["resources"]) == 50
    assert {key for key, spec in mappings.items() if spec["kind"] == "RELATIONAL"} == {
        "stock-and-purchasing", "fulfilment", "production-and-capacity"}
    assert sum(len(spec["relationships"]) for spec in mappings.values() if spec["kind"] == "PROPERTY_GRAPH") == 28

    tables = mappings["stock-and-purchasing"]["tables"]
    for table, expected in {
        "finished_items": {"finished_item_key": "item_id", "safety_stock": "safety_stock"},
        "inventory": {"inventory_id": "inventory_id", "source_reported_available": "reported_available",
                      "snapshot_inbound": "in_transit_qty", "uncovered_reserved_qty": "uncovered_reserved_qty"},
        "inventory_inbound": {"inbound_key": "inbound_id", "inbound_status": "status",
                              "in_transit_detail_quantity": "quantity"},
    }.items():
        fields = {f["iri"].split("#")[-1]: f["column"] for f in tables[table]["fields"]}
        assert expected.items() <= fields.items()
    # The reorder point happens to equal safety stock. Verify the approved property above as well.
    item, = (row for row in data["finished_items"] if row["item_id"] == "FG_A100")
    inv, = (row for row in data["inventory"] if row["inventory_id"] == "INV001")
    assert inv["item_id"] == item["item_id"] and Decimal(inv["available_qty"]) == Decimal(item["safety_stock"]) == 20
    chip, = (row for row in data["inventory"] if row["inventory_id"] == "INV004")
    inbound, = (row for row in data["inventory_inbound"] if row["inbound_id"] == "INB001")
    assert all(chip[k] == inbound[k] for k in ("item_id", "plant_id", "storage_location", "unit"))
    assert chip["last_updated"] == inbound["observed_at"] and inbound["status"] == "DELAYED"
    assert Decimal(chip["in_transit_qty"]) == Decimal(inbound["quantity"]) == 100
    assert Decimal(chip["reported_available"]) == 60

    june = [r for r in data["purchase_orders"] if r["observed_at"] == "2026-06-01 00:00:00"]
    assert len(june) == len({r["po_id"] for r in june}) == 14
    assert sum(r["plant_id"] == "P-N" for r in june) == 13
    assert [r["po_id"] for r in june if r["plant_id"] == "P-S"] == ["PO-06"]


def test_package_is_reproducible(bundle, tmp_path):
    files, manifest, data, graph, *_ = bundle
    assert set(manifest["facts"]) == set(init.load("manifest.json")["facts"]) | {
        "finished_items", "component_items", "wo_bom_freeze", "purchase_eta_history", "operation_dependencies"}
    assert (len(data), sum(map(len, data.values())), sum(len(data[k]) for k in manifest["facts"])) == (33, 582, 383)
    assert len(graph["nodes"]) == 199 and len(graph["relationships"]) == 311
    assert not set(manifest["facts"]).intersection(manifest["graph_sources"])
    assert manifest["application"] == "SEE_DEPLOYMENT_RECORD"
    assert "knowledge/workbench.json" in files and "knowledge/seeds.json" not in files
    april = json.loads(files[manifest["slices"]["april"]["keys"]])
    assert [len(april[name]) for name in ("customers", "customer_orders", "finished_items", "work_centers",
                                         "inventory", "operations", "work_center_calendar")] == [4, 4, 4, 5, 9, 12, 70]
    assert not set(april).intersection({"wo_bom_freeze", "purchase_eta_history", "metric_results"})
    assert init.write_output(tmp_path / "v2", files) == "EXPORTED"
    assert init.write_output(tmp_path / "v2", v2.compile_package()[0]) == "UNCHANGED"
    assert init.load("package/manifest.json")["version"] == "1.0.0"
    assert {r["order_id"] for r in data["customer_orders"] if r["plant_id"] == "PLANT1"} == {
        "SO1001", "SO1002", "SO1003", "SO1004"}
    assert scenarios.delivered_otd(data, init.load("scenarios/scenarios.json")["SC-01"])["value"] == "75.00"


@pytest.mark.parametrize("name,column,wrong", [
    ("purchase_eta_history", "supplier_id", "S01"), ("wo_bom_freeze", "need_date", "2026-07-01"),
    ("wo_bom_freeze", "line_path", "/BL-99"), ("wo_bom_freeze", "item_id", "P002"),
    ("inventory", "reported_available", 280), ("inventory_inbound", "plant_id", "P-N"),
    ("purchase_orders", "supplier_id", "SUP001"), ("purchase_orders", "received_quantity", 1),
])
def test_drift_rejected(bundle, name, column, wrong):
    _, manifest, records, *_ = bundle
    data = deepcopy(records)
    data[name][-1][column] = wrong
    with pytest.raises(ValueError):
        v2.check(data, manifest["facts"], manifest["slices"]["june"]["observation"])


def test_stock_and_roles(bundle):
    _, _, data, graph, *_ = bundle
    stocks = {r["item_id"]: r for r in data["inventory"] if r["plant_id"] == "PLANT1"}
    assert len(stocks) == 9
    chip = stocks["COMP_CHIP_X1"]
    assert [Decimal(chip[k]) for k in ("on_hand_qty", "reserved_qty", "in_transit_qty", "reported_available",
                                     "available_qty", "uncovered_reserved_qty")] == [180, 220, 100, 60, 0, 40]
    assert {r["status"] for r in data["inventory_inbound"] if r["plant_id"] == "PLANT1"} == {"DELAYED", "PLANNED"}
    assert {r["po_id"]: r["supplier_id"] for r in data["purchase_orders"] if r["plant_id"] == "PLANT1"} == {
        "PO9001": "SUP001", "PO9002": "SUP005"}
    properties = {n["source"]["key"]: n["properties"] for n in graph["nodes"]}
    assert properties["SUP001"]["single_source_flag"] == 1
    assert Decimal(properties["SUP001"]["on_time_rate"]) == Decimal("0.79")
    assert Decimal(properties["CUST_VIP_01"]["penalty_rate"]) == Decimal("0.08")
    assert properties["RA001"]["alternative_routing_id"] == "RT_A100_ALT"
    for key, hours in [("WC_SMT_01", "14.4"), ("WC_MANUAL_01", "9.84")]:
        center = properties[key]
        assert Decimal(center["standard_capacity_per_day"]) * Decimal(center["efficiency_factor"]) == Decimal(hours)
    assert len([r for r in data["work_center_calendar"] if r["wc_id"] == "WC_SMT_01"]) == 14
    assert not any(r["customer_id"] == "CUST_VIP_01" for r in data["customer_contracts"])


@pytest.mark.parametrize("case,qty,production,chip", [
    ("A", 100, 260, "205.2"), ("A", 300, 460, "409.2"), ("A", 500, 660, "613.2"), ("A", 1000, 1160, "1123.2"),
    ("B", 250, 230, "174.6"), ("B", 350, 330, "276.6"), ("B", 400, 380, "327.6"), ("B", 500, 480, "429.6"),
])
def test_dynamic_quantities(bundle, case, qty, production, chip):
    request = dict(init.load("scenarios/april.json")["inputs"][case], quantity=qty)
    result = scenarios.april_balance(bundle[2], request, protect_safety=False)
    assert result["production"] == production and result["gaps"]["COMP_CHIP_X1"] == Decimal(chip)
    protected = scenarios.april_balance(bundle[2], request, protect_safety=True)
    assert protected["production"] == result["target"]


def test_scope_and_unresolved_substitution(bundle):
    data = deepcopy(bundle[2])
    calculate = scenarios.april_balance
    with pytest.raises(ValueError, match="UNKNOWN_ORDER"):
        calculate(data, dict(order="SO9999"), protect_safety=False)
    with pytest.raises(ValueError, match="INVALID_CHANGE"):
        calculate(data, dict(order="SO1002", quantity=350), protect_safety=False)
    case = init.load("scenarios/april.json")["inputs"]["A"]
    gap = calculate(data, case, protect_safety=False)["gaps"]["COMP_CHIP_X1"]
    alt = next(Decimal(r["available_qty"]) for r in data["inventory"] if r["item_id"] == "COMP_CHIP_X1_ALT")
    assert gap - alt == Decimal("229.2")
    data["inventory"] = [r for r in data["inventory"] if r["item_id"] != "COMP_CHIP_X1"]
    with pytest.raises(ValueError, match="INCOMPLETE_APRIL_STOCK"):
        calculate(data, case, protect_safety=False)


@pytest.mark.parametrize("change", [{"quantity": -1}, {"quantity": 1000}, {"source_type": "OTHER"}])
def test_invalid_inbound_rejected(bundle, change):
    _, manifest, records, *_ = bundle
    data = deepcopy(records)
    data["inventory_inbound"][-1].update(change)
    with pytest.raises(ValueError, match="inbound"):
        v2.check(data, manifest["facts"], manifest["slices"]["june"]["observation"])


def test_split_inbound_never_counted_as_extra_supply(bundle):
    _, manifest, records, *_ = bundle
    data = deepcopy(records)
    rows = data["inventory_inbound"]
    row = next(r for r in rows if r["inbound_id"] == "INB001")
    row["quantity"] = 60
    rows.append(dict(row, inbound_id="split", quantity=40))
    observation = manifest["slices"]["june"]["observation"]
    v2.check(data, manifest["facts"], observation)
    rows[-1]["quantity"] = 41
    with pytest.raises(ValueError, match="inbound"):
        v2.check(data, manifest["facts"], observation)


def test_unlisted_quantity_and_material_change(bundle):
    data = deepcopy(bundle[2])
    request = dict(order="SO1002", quantity=317, change="SET")
    result = scenarios.april_balance(data, request, protect_safety=False)
    assert result["production"] == 297 and result["gaps"]["COMP_CHIP_X1"] == Decimal("242.94")
    added = scenarios.april_balance(data, dict(request, change="ADD"), protect_safety=False)
    assert added["production"] == 497 and added["gaps"]["COMP_CHIP_X1"] == Decimal("446.94")
    line = next(r for r in data["bom_items"] if r["bom_line_id"] == "BOMI_A100_1")
    line["scrap_rate"] = "0.03"
    changed = scenarios.april_balance(data, request, protect_safety=False)
    assert changed["gaps"]["COMP_CHIP_X1"] == Decimal("245.91")
    assert "COMP_BOARD_A" not in changed["gaps"]
    assert changed["gaps"]["COMP_TESTKIT"] == result["gaps"]["COMP_TESTKIT"] == 77
    data["bom_headers"].append(dict(next(r for r in data["bom_headers"] if r["bom_id"] == "BOM_A100"),
                                    bom_id="conflicting-version"))
    with pytest.raises(ValueError, match="AMBIGUOUS_BOM"):
        scenarios.april_balance(data, request, protect_safety=False)
