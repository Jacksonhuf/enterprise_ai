"""P2-1 review at the actual B1, C1, A5 and C2 boundaries. No external clients."""
from copy import deepcopy
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.tests.contract.test_authoring_rest import HEADERS, IMPORT, make_app
from cognitive_platform.c1_workbench import _digest
from cognitive_platform.domains.a_assets.a5_graph import inspect_graph
from cognitive_platform.domains.a_assets.a5_model import Anchor, Resource, candidate_digest
from cognitive_platform.domains.a_assets.a5_validation import SelectedRelation, inspect, structure_digest
from cognitive_platform.domains.c_resources.c1_model import DataSource
from cognitive_platform.domains.c_resources.c2_model import Dependencies, ResourceRef, RuntimeKey
from cognitive_platform.domains.c_resources.c2_obda import compile_config

from scripts.initialization.supply_chain import foundation as p2
from scripts.initialization.supply_chain import initialize as init
from scripts.initialization.supply_chain.mappings.catalog import candidate
from scripts.initialization.supply_chain.mappings.foundation import graph_details, graph_inventory, scalar
from scripts.initialization.supply_chain.metadata.calls import authoring_request, matches_initial_source, matches_location
from scripts.initialization.supply_chain.ontology import v1_3
from scripts.initialization.supply_chain.validation import scenarios


@pytest.fixture(scope="module")
def review():
    return p2.preview()


@pytest.fixture
def data():
    return init.build_rows(init.load("manifest.json")["observation"])


def test_review_and_import(review):
    report, manifest, ttl, _, _, _ = review
    assert report["model"]["levels"] == ["PASSED"] * 3 + ["NOT_APPLICABLE"]
    assert report["status_corrections_at_cutoff"] == ["SO-006", "SO-007"]
    assert report["planning_fixture"]["uncovered_operations"] == ["RO-1-3"]
    assert report["application"] == "NOT_RUN" and report["resources_in_inventory"] == 43
    assert set(manifest) == {"version", "ontology", "facts", "schemas", "graph", "observation"}
    assert p2.preview()[0] == report
    request = authoring_request(manifest, v1_3.MEMBER, ttl)
    response = TestClient(make_app()).post(IMPORT, json=request.model_dump(), headers=HEADERS)
    assert response.status_code == 200, response.text
    assert response.json()["digest"] == report["model"]["package_sha256"]
    assert response.json()["technical_status"] == "CANDIDATE"


def test_graph_forms_and_batch(review):
    check_graph_forms(review, init.TABLES)


def check_graph_forms(review, schema):
    _, _, _, index, graph, groups = review
    resource = Resource(resource_id="test-graph", revision=1, source_id="fixture", source_revision=1)
    form = graph_inventory(graph, resource, tables=schema).model_dump()
    manifest = dict(**form, digest=_digest(form))
    details = list(graph_details(groups, manifest, schema=schema))
    assert len(details) == len(form["edges"]) == 28
    assert len({d.predicate for d in details}) == 23
    failures = {d.relationship: issues for d in details
                if (issues := inspect_graph(d, index["entities"], manifest))}
    assert failures == {}
    line = next(d for d in details if d.relationship == "has_line_alternative")
    assert (line.start.keys, line.end.keys) == (("bom_line_id",), ("alternative_id",))
    assert ("END", "substitution_ratio") in {(f.owner, f.name) for f in line.fields}
    assert inspect_graph(line.model_copy(update={"direction": "IN"}), index["entities"], manifest)
    assert p2.graph_action(graph, deepcopy(graph)) == "REUSE"
    with pytest.raises(ValueError, match="approval"):
        p2.graph_action(graph, init.load("package/graph_data/projection.json"))
    changed = deepcopy(graph)
    changed["relationships"].pop()
    with pytest.raises(ValueError, match="drift"):
        p2.graph_action(graph, changed)


def relation(table, ref, database, facts, schema):
    spec = schema[table]
    return SelectedRelation(
        ref.source_id, 1, ref.resource_id, 1, database, table,
        tuple((c.name, scalar(c)) for c in spec.columns), "0" * 64, "1" * 64,
        frozenset(c.name for c in spec.columns), ((spec.key,), *spec.unique),
        frozenset(c.name for c in spec.columns if c.nullable),
        tuple((col, database, target, ((col, key),)) for col, target, key in spec.foreign_keys if target in facts),
    )


@pytest.mark.parametrize("group", ["fulfilment", "stock-and-purchasing", "production-and-capacity"])
def test_selected_relations_and_obda(review, group):
    check_obda(review, group, init.TABLES)


def check_obda(review, group, schema):
    report, manifest, ttl, index, _, groups = review
    anchor = Anchor(**manifest["ontology"], digest=report["model"]["package_sha256"])
    spec = groups[group]
    resources = {table: Resource(resource_id=table, source_id="fixture", revision=1, source_revision=1)
                 for table in spec["tables"]}
    relations = {t: relation(t, ref, spec["schema"], manifest["facts"], schema) for t, ref in resources.items()}
    value = candidate(group, spec, anchor, resources)
    assert not inspect(value, index["entities"], relations)
    deps = Dependencies(
        key=RuntimeKey(asset_id="a"*32, mapping_id=group), lifecycle_revision=1, review_revision=1,
        review_ref="fixture", model_domain=anchor.domain, model_id=anchor.model, model_version=anchor.version,
        model_digest=anchor.digest, mapping_revision=1, mapping_digest=candidate_digest(value),
        mapping_approval_ref="fixture", structure_digest=structure_digest(relations),
        source_id="fixture", source_revision=1, connection_digest="0"*64,
        resources=tuple(ResourceRef(resource_id=t, revision=1, availability_ref="fixture") for t in resources),
    )
    derivation = SimpleNamespace(snapshot=SimpleNamespace(candidate=value), relations=tuple(relations.values()),
                                 members=((v1_3.MEMBER, ttl, init.digest(ttl)),))
    config = compile_config(SimpleNamespace(dependencies=deps, derivation=derivation), 1)
    assert len(config.terms) == len(value.items)
    assert all("cognitive_platform_data" in config.obda and t in config.obda for t in resources)
    assert "ontology_demo_database" not in config.obda


def test_planning_is_independent_of_fulfilment(data, review):
    report, manifest, *_ = review
    observation = manifest["observation"]
    frozen = {(): "BH-01", ("BL-01",): "BH-02"}
    expected = report["planning_fixture"]
    data["atp_commitments"].clear()
    data["customer_orders"][0]["status"] = "OPEN"
    data["production_orders"][0]["planned_start"] = "2026-06-09 00:00:00"
    assert p2.plan_input(data, observation, "WO-01", frozen) == expected
    assert sorted((path, amount) for item, path, amount in expected["paths"] if item == "M004") == [
        (("BL-01", "BL-05"), 60), (("BL-03",), 60)]
    assert scenarios.bom_version(data, "P001", "P-N", "2026-05-31") == "BH-OLD"
    assert scenarios.bom_version(data, "P001", "P-N", "2026-06-01") == "BH-01"
    assert scenarios.bom_version(data, "P001", "P-N", "2026-05-31", frozen=frozen) == "BH-01"
    changed = dict(observation, demand_date="2026-05-31")
    assert p2.plan_input(data, changed, "WO-01", frozen)["root_differs"]
    with pytest.raises(ValueError, match="planning snapshot"):
        p2.plan_input(data, observation, "WO-01", {(): "BH-OLD"})
    for bad in ({(): "BH-01"}, {**frozen, ("BL-03",): "BH-01"}, {**frozen, ("BL-01",): "BH-S1"}):
        with pytest.raises(ValueError):
            p2.plan_input(data, observation, "WO-01", bad)
    data["bom_headers"].append(dict(data["bom_headers"][0], bom_id="new"))
    with pytest.raises(ValueError, match="AMBIGUOUS"):
        scenarios.leaf_demand(data, expected["request"])
    assert scenarios.leaf_demand(data, expected["request"], frozen=frozen) == expected["totals"]
    assert p2.plan_input(data, observation, "WO-01", frozen)["dated_roots"] == ["BH-01", "new"]
    data["bom_headers"].pop()
    data["bom_items"].append(data["bom_items"][1])
    with pytest.raises(ValueError, match="DUPLICATE_BOM_PATH"):
        p2.plan_input(data, observation, "WO-01", frozen)


def test_complete_inbound_and_partial_receipts(data, review):
    _, manifest, *_ = review
    request = init.load("scenarios/scenarios.json")["SC-02"]
    sets = scenarios.stock_sets(data, {**request, "item": "M003"})
    with pytest.raises(ValueError, match="UNPROVEN_EMPTY"):
        scenarios.stock_result(sets, 120)
    p2.check_baseline(data, manifest["facts"])
    assert scenarios.stock_result(sets, 120, complete_empty_as_zero=True)["short"] == 0
    rows = data["inventory_inbound"]
    rows[0]["quantity"] = 10
    rows.append(dict(rows[0], inbound_id="partial", quantity=5))
    init.validate_source(data, manifest["facts"])
    assert scenarios.stock_result(scenarios.stock_sets(data, request), 180)["projected"] == 160
    rows.pop()
    with pytest.raises(ValueError, match="balance"):
        init.validate_source(data, manifest["facts"])
    rows.pop(0)
    with pytest.raises(ValueError, match="coverage"):
        init.validate_source(data, manifest["facts"])
    with pytest.raises(ValueError, match="drift"):
        p2.check_baseline(data, manifest["facts"])


def test_immediate_alternative_and_snapshot_grade(data, review):
    fixture = init.load("scenarios/scenarios.json")
    data["customers"][0]["priority_level"] = "STANDARD"
    init.validate_source(data, review[1]["facts"])
    assert scenarios.delivered_otd(data, fixture["SC-01"])["value"] == "75.00"
    data["inventory_inbound"] = [dict(data["inventory_inbound"][0], item_id="M005", quantity=999)]
    facts, converted = scenarios.alternative_facts(data, fixture["SC-03"], fixture["SC-02"])
    assert facts == (True, True, True, True) and converted == 24
    rejected, _ = scenarios.alternative_facts(data, dict(fixture["SC-03"], alternative="ALT-02"), fixture["SC-02"])
    assert rejected[0] is False
    with pytest.raises(ValueError, match="SCOPE"):
        scenarios.alternative_facts(data, fixture["SC-03"], dict(fixture["SC-02"], item="M003"))


def test_history_requires_continuous_observations_of_one_purchase(data):
    purchase = next(row for row in data["purchase_orders"] if row["po_id"] == "PO-04")
    prior = [dict(purchase, observed_at=f"2026-05-{day} 00:00:00", expected_arrival_date=f"2026-06-{eta}")
             for day, eta in [(30, "07"), (31, "09")]]
    assert scenarios.daily_etas([purchase], purchase) is None
    assert scenarios.daily_etas([prior[0], purchase], purchase) is None
    assert scenarios.daily_etas([purchase, *prior], purchase) == ("2026-06-07", "2026-06-09", "2026-06-11")
    for wrong in (dict(purchase, supplier_id="S01"), dict(purchase, observed_at="2026-06-02 00:00:00"),
                  dict(purchase, expected_arrival_date="2026-06-10"), prior[0]):
        with pytest.raises(ValueError):
            scenarios.daily_etas([*prior, wrong], purchase)


def test_legacy_ttl_checkout_and_graph_roles(review):
    manifest = init.load("manifest.json")
    baseline = (init.MODULE / manifest["ontology"]["baseline"]).read_bytes()
    assert init.digest(baseline.replace(b"\r\n", b"\n")) == (
        init.load("package/manifest.json")["evidence"]["model"]["baseline_file_lf_sha256"])
    entities = {entry["iri"]: entry for entry in review[3]["entities"]}
    for name in ("has_line_alternative", "contains_bom_line", "has_bom_header"):
        link = entities[str(v1_3.SC[name])]
        assert link["inverse_functional"] and not link["functional"]
    for name in ("order_customer_grade", "order_plant_key", "item_base_unit", "inventory_on_hand",
                 "inventory_reserved", "inbound_status", "planned_quantity"):
        field = entities[str(v1_3.SC[name])]
        assert field["functional"] and field["labels"]


def test_initial_registration_readback():
    source = DataSource("fixture", "MYSQL", "review", "localhost", 3306)
    row = dict(asdict(source), revision=1, enabled=True)
    assert matches_initial_source(row, source)
    for drift in (dict(enabled=False), dict(revision=2), dict(port=3307), dict(credential_ref="changed")):
        assert not matches_initial_source({**row, **drift}, source)
    location = dict(database="fixture", object_name="shifts", table_comment="班次")
    assert matches_location(location, dict(location, description=None))
    assert not matches_location(location, dict(location, description="different"))
    assert not matches_location(location, dict(location, table_comment="different"))
    assert not matches_location(location, dict(location, database="other"))
