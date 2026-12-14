"""Database-free fixture tests and existing ABC contract checks."""

import json
import re
import sqlite3
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.tests.contract.test_authoring_rest import HEADERS, IMPORT, REGISTER, make_app
from cognitive_platform.domains.a_assets.a5_model import Anchor, GraphImport, RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_validation import inspect
from cognitive_platform.domains.b_cognition import b2_model as b2
from cognitive_platform.domains.b_cognition import b32_model as b32
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, Model, Version, package
from cognitive_platform.domains.b_cognition.b1_rdf import inspect_version
from cognitive_platform.domains.b_cognition.b2_validation import validate_expression

from scripts.initialization.supply_chain.business_data.schema import TABLES
from scripts.initialization.supply_chain.business_data.seed import build_rows
from scripts.initialization.supply_chain.graph_data.projection import stage_graph
from scripts.initialization.supply_chain.initialize import MEMBER, check_inputs, compare_output, load, write_output
from scripts.initialization.supply_chain.knowledge.payloads import b2_payload, b3_payload
from scripts.initialization.supply_chain.mappings.catalog import candidate
from scripts.initialization.supply_chain.metadata.calls import a4_requests, authoring_request, c1_graph, c1_relational
from scripts.initialization.supply_chain.validation import scenarios as calc
from scripts.initialization.supply_chain.validation.checks import validate_source
from scripts.initialization.supply_chain.validation.local_verify import management_layout


@pytest.fixture(scope="module")
def compiled():
    return check_inputs()


@pytest.fixture
def data():
    return build_rows(load("manifest.json")["observation"])


def test_compilation_and_file_idempotence(compiled, tmp_path):
    evidence, files = compiled
    assert evidence["source_tables"] == 31
    assert evidence["fact_tables"] == 11 and evidence["metadata_definitions"] == 29
    assert evidence["knowledge_assets"] == 41 and evidence["local"] == "NOT_RUN"
    assert evidence["model"]["validation_profile"] == {
        "1": "PASSED", "2": "PASSED", "3": "PASSED", "4": "NOT_APPLICABLE",
    }
    out = tmp_path / "bundle"
    assert write_output(out, files) == "EXPORTED"
    assert write_output(out, files) == "UNCHANGED"
    assert compare_output(out, files)
    for path, expected in json.loads(files["manifest.json"])["files"].items():
        assert sha256((out / path).read_bytes()).hexdigest() == expected
    target = out / "business_data/01-source-schema.sql"
    target.write_bytes(b"changed by another owner")
    with pytest.raises(ValueError, match="Output differs"):
        write_output(out, files)
    assert target.read_bytes() == b"changed by another owner"


def test_management_layout_includes_mysql_generated_checks_and_column_types(compiled):
    _, files = compiled
    columns, checks = management_layout(files["metadata/02-reused-migrations.sql"].decode())
    assert len(columns) == 29
    assert sum(map(len, columns.values())) == 166
    assert dict(columns["b1_reference"])["edge_digest"] == "binary(32)"
    assert dict(columns["c1_source"])["port"] == "smallint unsigned"
    assert len(checks) == 19
    assert {f"c1_resource_chk_{i}" for i in range(1, 5)} <= checks
    assert "a1_asset_kind_be131" in checks
    assert "a1_asset_kind_be13" not in checks


@pytest.mark.parametrize("table,column,new_value", [
    ("customer_orders", "customer_id", "missing-customer"),
    ("inventory", "storage_location", "S-A"),
    ("inventory_inbound", "quantity", 999),
    ("production_orders", "routing_id", "RT-03"),
    ("bom_headers", "effective_to", "2026-01-01"),
])
def test_invalid_business_links_are_rejected(data, table, column, new_value):
    data[table][0][column] = new_value
    with pytest.raises(ValueError):
        validate_source(data, load("manifest.json")["facts"])


def test_shared_mysql_definition_and_insert_payload_in_memory(compiled):
    _, files = compiled

    def replay(ddl, seed):
        def remove_mysql_only(source):
            source = re.sub(r"(?m)^(?:--|SET NAMES|USE|START TRANSACTION|COMMIT).*$", "", source)
            source = re.sub(r" ENGINE=InnoDB[^;\n]*", "", source)
            return re.sub(r" COMMENT '[^'\n]*'", "", source)

        connection = sqlite3.connect(":memory:")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(remove_mysql_only(ddl.decode()))
        connection.executescript("BEGIN;\n" + remove_mysql_only(seed.decode()) + "\nCOMMIT;")
        return connection

    with replay(files["business_data/01-source-schema.sql"], files["business_data/02-source-seed.sql"]) as raw, \
         replay(files["business_data/03-facts-schema.sql"], files["business_data/04-facts-seed.sql"]) as facts:
        for name in load("manifest.json")["facts"]:
            key = TABLES[name].key
            assert raw.execute(f"PRAGMA table_info({name})").fetchall() == facts.execute(
                f"PRAGMA table_info({name})").fetchall()
            assert raw.execute(f"PRAGMA foreign_key_list({name})").fetchall() == facts.execute(
                f"PRAGMA foreign_key_list({name})").fetchall()
            assert raw.execute(f"SELECT * FROM {name} ORDER BY {key}").fetchall() == facts.execute(
                f"SELECT * FROM {name} ORDER BY {key}").fetchall()
        assert not raw.execute("PRAGMA foreign_key_check").fetchall()
        assert not facts.execute("PRAGMA foreign_key_check").fetchall()
    raw.close()
    facts.close()


def test_graph_independent_keys_and_parameterized_load_contract(compiled):
    _, files = compiled
    graph = json.loads(files["graph_data/projection.json"])
    idx = {(node["source"]["table"], node["source"]["key"]): node for node in graph["nodes"]}
    assert set(idx["items", "M001"]["labels"]) == {"Item", "FinishedItem", "ComponentItem"}
    approved = idx["bom_alternatives", "ALT-01"]
    assert approved["properties"]["substitution_ratio"] == "0.5000"
    line = idx["bom_items", "BL-02"]["iri"]
    contract = idx["customer_contracts", "CV-01"]
    assert contract["properties"]["allows_substitution"] == 1
    assert contract["properties"]["valid_to"] == "2027-01-01"
    assert any(row["start"] == line and row["type"] == "has_line_alternative"
               and row["end"] == approved["iri"] for row in graph["relationships"])
    assert not {"inventory", "customer_orders", "atp_commitments"} & {table for table, _ in idx}
    plan = json.loads(files["graph_data/neo4j-parameters.json"])
    assert all("UNWIND $rows" in item["query"] and "DETACH DELETE" not in item["query"]
               for item in plan["transaction"])

    class Transaction:
        def __init__(self, missing=False):
            self.missing = missing
            self.calls = 0

        def run(self, query, parameters):
            self.calls += 1
            count = len(parameters["rows"])
            return SimpleNamespace(single=lambda strict: {"applied": count - int(self.missing)})

    tx = Transaction()
    stage_graph(tx, plan)
    assert tx.calls == len(plan["transaction"])
    failed = Transaction(missing=True)
    with pytest.raises(ValueError, match="roll back"):
        stage_graph(failed, plan)
    assert failed.calls == 1


def test_otd_scope_before_output_and_no_eligible(data):
    scenario = load("scenarios/scenarios.json")["SC-01"]
    expected = load("scenarios/oracle.json")["SC-01"]
    assert calc.delivered_otd(data, scenario)["eligible"] == expected["eligible"]
    assert calc.delivered_otd(data, {**scenario, "start": "2025-06-01", "end": "2025-07-01"})["value"] is None
    assert calc.delivered_otd(data, {**scenario, "plant": "P-S"})["eligible"] == ["SO-009"]
    assert calc.direct_otd(data["metric_results"], scenario, authorized_scope="P-N/STRATEGIC/2026-06") == "75.00"
    with pytest.raises(PermissionError, match="DENIED"):
        calc.direct_otd(data["metric_results"], scenario, authorized_scope="P-S/STRATEGIC/2026-06")
    for field, value in (("unit", "EA"), ("grain", "ORDER"), ("time_role", "ACTUAL_DATE"),
                         ("observed_at", "2026-06-30 00:00:00")):
        changed = [{**data["metric_results"][0], field: value}]
        with pytest.raises(ValueError):
            calc.direct_otd(changed, scenario, authorized_scope="P-N/STRATEGIC/2026-06")


def test_stock_collections_and_bad_join(data):
    fixture = load("scenarios/scenarios.json")["SC-02"]
    expected = load("scenarios/oracle.json")["SC-02"]
    sets = calc.stock_sets(data, fixture)
    result = calc.stock_result(sets, fixture["need"])
    assert result == {k: v for k, v in expected.items() if k != "invalid_join"}
    assert sum(available - sets["reserved"][key] + incoming
               for key, available in sets["on_hand"].items() for incoming in sets["inbound"].values()) == (
        len(sets["inbound"]) * result["current"] + len(sets["on_hand"]) * result["inbound"]
    ) == expected["invalid_join"]
    data["inventory_inbound"].append(deepcopy(data["inventory_inbound"][0]))
    with pytest.raises(ValueError, match="DUPLICATE"):
        calc.stock_sets(data, fixture)
    data["inventory_inbound"].pop()
    data["inventory_inbound"][0]["unit"] = "KG"
    with pytest.raises(ValueError, match="UNIT"):
        calc.stock_sets(data, fixture)


@pytest.mark.parametrize("index", range(4))
def test_cr03_four_way_evidence_and_policies(data, index):
    scenarios = load("scenarios/scenarios.json")
    oracle = load("scenarios/oracle.json")["SC-03"]
    facts, equivalent = calc.alternative_facts(data, scenarios["SC-03"], scenarios["SC-02"])
    assert facts == (True,) * 4 and equivalent == oracle["converted_stock"]
    for replacement, result in ((None, "one_missing"), (False, "one_false")):
        faulty = list(facts)
        faulty[index] = replacement
        assert calc.evaluate_alternative(faulty) == oracle[result]
    assert calc.evaluate_alternative((False, None, True, True)) == oracle["mixed_kleene"]
    assert calc.evaluate_alternative((False, None, True, True),
                                     policy="REQUIRE_COMPLETE") == oracle["mixed_require_complete"]
    assert calc.evaluate_alternative(facts, applicable=False) == oracle["not_applicable"]
    assert calc.evaluate_alternative(facts, applicable=None) == oracle["unknown_applicability"]


def test_material_readiness_and_capacity_negative_cases(data):
    scenarios = load("scenarios/scenarios.json")
    oracle = load("scenarios/oracle.json")
    assert calc.leaf_demand(data, scenarios["SC-04"]) == oracle["SC-04"]["leaves"]
    assert calc.capacity(data, scenarios["SC-07"]) == oracle["SC-07"]
    data["work_center_maintenance_schedule"].append({
        **data["work_center_maintenance_schedule"][0], "maintenance_id": "MT-02",
        "start_datetime": "2026-06-10 10:15:00",
    })
    assert calc.capacity(data, scenarios["SC-07"]) == oracle["SC-07"]
    with pytest.raises(ValueError, match="BUDGET"):
        calc.leaf_demand(data, scenarios["SC-04"], budget=1)
    data["bom_items"][0]["component_item_id"] = "P001"
    with pytest.raises(ValueError, match="CYCLE"):
        calc.leaf_demand(data, scenarios["SC-04"])
    data["bom_headers"].clear()
    with pytest.raises(ValueError, match="AMBIGUOUS_BOM"):
        calc.leaf_demand(data, scenarios["SC-04"])


@pytest.fixture(scope="module")
def semantic_index(compiled):
    evidence, files = compiled
    manifest = load("manifest.json")
    key = Version(Model("supply-chain", "supply-chain"), "1.2.0")
    ttl = files[f"ontology/{MEMBER}"]
    limits = Limits()
    packed, fingerprint, stage = package((Member(MEMBER, ttl),), limits)
    _, index = inspect_version(key, packed, stage, limits)
    assert manifest["ontology"]["version"] == key.version
    assert fingerprint == evidence["model"]["package_sha256"]
    return Anchor(domain=key.model.domain, model=key.model.model, version=key.version, digest=fingerprint), index


def test_b1_http_and_c1_seed_model_shapes(compiled, semantic_index):
    _, files = compiled
    api = TestClient(make_app())
    request = authoring_request(load("manifest.json"), MEMBER, files[f"ontology/{MEMBER}"])
    imported = api.post(IMPORT, json=request.model_dump(), headers=HEADERS)
    assert imported.status_code == 200, imported.text
    assert imported.json()["digest"] == semantic_index[0].digest
    assert imported.json()["technical_status"] == "CANDIDATE"
    spec = json.loads(files["metadata/resources.json"])["resources"]
    assert all(row["actual_resource_id"] is None and row["observed_at"] is None for row in spec)
    relational = next(row for row in spec if row["key"] == "facts.inventory")
    origins = {"erp.inventory": ("isolated-source-r1", "isolated-batch")}
    c1 = c1_relational(relational, resource_id="isolated-r1", source_id="isolated-s", origins=origins)
    assert c1.location.table_comment is None
    with pytest.raises(ValueError):
        c1_relational(relational, resource_id="isolated-r1", source_id="isolated-s", origins={})
    graph = spec[-1]
    refs = {source: f"isolated-graph-{i}" for i, source in enumerate(graph["origins"])}
    resource = c1_graph(graph, resource_id="isolated-g", source_id="isolated-gs", database="fixture-db",
                        batch="isolated-batch", origins=refs)
    assert resource.location.subgraph == "T04SupplyChain"


def test_mapping_models_and_type_checks(compiled, semantic_index):
    _, files = compiled
    anchor, index = semantic_index
    mappings = json.loads(files["mappings/catalog.json"])
    sql_types = {"CHAR": "string", "INT": "integer", "DECIMAL": "decimal", "TINYINT": "integer",
                 "DATE": "date", "DATETIME": "dateTime", "TIME": "time", "JSON": "unsupported",
                 "VARCHAR": "string"}
    for name, spec in mappings.items():
        if spec["kind"] == "RELATIONAL":
            resources = {table: Resource(resource_id=f"contract-{table}", source_id="contract-source",
                                         revision=1, source_revision=1) for table in spec["tables"]}
            relations = {
                res.resource_id: RelationStructure(res.source_id, res.source_revision, res.resource_id,
                                                   res.revision, spec["schema"], table,
                                                   tuple((col.name, sql_types[col.sql_type.split("(")[0]])
                                                         for col in TABLES[table].columns))
                for table, res in resources.items()
            }
            assert not inspect(candidate(name, spec, anchor, resources), index["entities"], relations)
        else:
            resources = {"graph": Resource(resource_id="contract-g", source_id="contract-gs",
                                           revision=1, source_revision=1)}
            verified = GraphImport(source_manifest="graph_data/projection.json", format_version="1.0",
                                   fingerprint=sha256(files["graph_data/projection.json"]).hexdigest())
            value = candidate(name, spec, anchor, resources, verified)
            assert value.graph_import.compatibility == "UNVERIFIED" and not value.items
            assert not inspect(value, index["entities"], {})


def test_professional_shapes_and_local_context(semantic_index):
    anchor, index = semantic_index
    definitions = {entity["iri"]: SimpleNamespace(domains=tuple(entity["domains"]),
                                                  ranges=tuple(entity["ranges"]))
                   for entity in index["entities"]}
    knowledge = load("knowledge/seeds.json")
    refs, method = {}, None
    for entry in knowledge["assets"]:
        category = entry["category"]
        if category in ("B2.1", "B2.2", "B2.3"):
            value = b2_payload(entry, anchor)
            if getattr(value, "expression", None):
                validate_expression(value.expression, lambda ref: definitions[ref.iri])
            refs[entry["id"]] = b2.B2Reference(kind=value.kind, object_id=entry["id"],
                                              revision=1, digest=b2.fingerprint(value))
        elif category in ("B2.4", "B2.5"):
            with pytest.raises(ValueError, match="no supported"):
                b2_payload(entry, anchor)
    # Fixtures exercise the strict references with explicit revisions. These values
    # are not written to the package and are not approvals.
    for entry in sorted(knowledge["assets"], key=lambda value: value["id"] == "readiness-method"):
        category = entry["category"]
        if category.startswith("B3"):
            value = b3_payload(entry, anchor, knowledge["dependencies"], refs)
            refs[entry["id"]] = b32.B3Reference(kind=category, object_id=entry["id"],
                                               revision=1, digest=b32.fingerprint(value))
            if category == "B3.2":
                method = value
    expected = load("scenarios/oracle.json")["SC-05"]
    assert [step.id for step in method.steps] == expected["local_steps"]
    assert any(ref.position == "S04" and ref.necessity == "CONDITIONAL" and ref.condition
               and ref.target.object_id == expected["conditional"] for ref in method.references)
    assert {ref.target.object_id for ref in method.references
            if ref.target.source == "B2" and ref.necessity == "REQUIRED"} >= set(expected["public"])
    calls = a4_requests("a" * 32, version="1", digest=refs["readiness-method"].digest, activation_revision=2)
    assert calls[-1]["json"]["references"][0]["steps"] == ["S04"]
    assert calls[-1]["json"]["references"][0]["exact"]["activation_revision"] == 2


def test_unrelated_ttl_import_without_supply_chain_package():
    from cognitive_platform.main import app

    start = TestClient(app)
    assert start.get("/health").status_code == 200
    ttl = b'@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:facilities:Room> a owl:Class .'
    template = {"ontology": {"domain": "facilities", "model": "room-model", "version": "1.0"}}
    request = authoring_request(template, "rooms.ttl", ttl).model_dump()
    request["name"] = "Facilities"
    client = TestClient(make_app())
    result = client.post(IMPORT, json=request, headers=HEADERS)
    assert result.status_code == 200
    reference = {"professional_ref": {"kind": "B1_MODEL", "domain": "facilities", "object_id": "room-model"},
                 "owner": {"kind": "USER", "subject": "demo-engineer"}}
    assert client.post(REGISTER, json=reference, headers=HEADERS).status_code == 200
