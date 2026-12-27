"""Build the offline P2 candidate. No database, loader, approvals or publication."""
import argparse
import json
from decimal import Decimal

from rdflib import Graph

from . import foundation, initialize as init
from .business_data import april
from .business_data.extension import SCHEMA
from .graph_data.projection import LABELS
from .knowledge.v2_forms import forms, rules
from .knowledge.v2_metrics import templates
from .mappings.foundation import foundation_catalog
from .ontology import v1_3
from .validation import scenarios
from .validation.checks import require, validate_layout


OUTPUT = init.ROOT / "package_v2"


def rows(manifest, corrections):
    data = init.build_rows(manifest["observation"])
    for order in data["customer_orders"]:
        if order["order_id"] in corrections:
            order["status"] = "DELIVERED"
    data["wo_bom_freeze"] = [
        dict(freeze_id=key, prod_order_id="WO-01", freeze_batch="WO-01-F1", line_path=path, bom_id=bom,
             item_id=item, plant_id="P-N", need_date="2026-06-10", frozen_at="2026-06-01 00:00:00",
             origin="SIMULATED_RELEASE")
        for key, path, bom, item in (("FZ-01", "/", "BH-01", "P001"), ("FZ-02", "/BL-01", "BH-02", "M001"))
    ]
    po = next(p for p in data["purchase_orders"] if p["po_id"] == "PO-04")
    data["purchase_eta_history"] = [
        dict(observation_id="ETA-" + day, po_id=po["po_id"], observed_at=day + " 00:00:00",
             observation_batch="obs-" + day, supplier_id=po["supplier_id"], item_id=po["item_id"],
             plant_id=po["plant_id"], storage_location=po["storage_location"], unit=po["unit"],
             expected_arrival_date=eta, origin="PO_SNAPSHOT" if day == "2026-06-01" else "SIMULATED_HISTORY")
        for day, eta in (("2026-05-30", "2026-06-07"), ("2026-05-31", "2026-06-09"), ("2026-06-01", "2026-06-11"))
    ]
    april_keys = april.extend(data)
    return data, april_keys


def check(data, facts, observation):
    index = validate_layout(data, facts, SCHEMA)
    frozen = {}
    for row in data["wo_bom_freeze"]:
        header = index["bom_headers"][row["bom_id"]]
        require(all(row[k] == header[k] for k in ("plant_id", "item_id"))
                and (row["prod_order_id"], row["freeze_batch"]) == ("WO-01", "WO-01-F1")
                and row["need_date"] == observation["demand_date"]
                and header["effective_from"] <= row["frozen_at"][:10] < header["effective_to"]
                and row["frozen_at"] <= observation["instant"].replace("T", " ").removesuffix("Z"),
                "Inconsistent freeze")
        path = row["line_path"]
        require(path.startswith("/") and "//" not in path and (path == "/" or not path.endswith("/")), "Invalid path")
        frozen[tuple(path[1:].split("/")) if path != "/" else ()] = row["bom_id"]
    replay = foundation.plan_input(data, observation, "WO-01", frozen)
    require(replay["totals"] == init.load("scenarios/oracle.json")["SC-04"]["leaves"], "Unexpected leaf quantities")
    dates = scenarios.daily_etas(data["purchase_eta_history"], index["purchase_orders"]["PO-04"])
    require(dates == ("2026-06-07", "2026-06-09", "2026-06-11"), "ETA history mismatch")
    for line in data["operations"]:
        order = index["production_orders"][line["prod_order_id"]]
        template = index["routing_operations"][line["routing_operation_id"]]
        require(template["routing_id"] == order["routing_id"] and template["wc_id"] == line["wc_id"],
                "Inconsistent operation")
    for edge in data["operation_dependencies"]:
        require(all(index["operations"][edge[k]]["prod_order_id"] == edge["prod_order_id"]
                    for k in ("predecessor_id", "successor_id")), "Cross-order dependency")
    for row in data["inventory"]:
        if row["plant_id"] != april.PLANT:
            continue
        net = Decimal(row["on_hand_qty"]) - Decimal(row["reserved_qty"])
        require(Decimal(row["available_qty"]) == max(net, 0) and Decimal(row["uncovered_reserved_qty"]) == max(-net, 0)
                and Decimal(row["reported_available"]) == net + Decimal(row["in_transit_qty"])
                and row["reservation_scope"] == "SOURCE_HORIZON" and row["last_updated"] == april.AS_OF,
                "April balance mismatch")
    inbound = {}
    for row in data["inventory_inbound"]:
        qty = Decimal(row["quantity"])
        require(row["source_type"] == "PO" and qty >= 0, "Invalid inbound source or quantity")
        po = index["purchase_orders"][row["source_id"]]
        require(all(po[k] == row[k] for k in ("status", "plant_id", "item_id", "expected_arrival_date",
                                                "unit", "storage_location", "observed_at")), "PO scope mismatch")
        inbound[po["po_id"]] = inbound.get(po["po_id"], 0) + qty
    for key, po in index["purchase_orders"].items():
        require(key in inbound, "Missing inbound evidence")
        ordered = Decimal(po["ordered_quantity"])
        received = Decimal(po["received_quantity"])
        require(received >= 0 and inbound[key] == ordered - received, "Purchase inbound balance mismatch")
        require(any(all(link[k] == po[k] for k in ("plant_id", "item_id", "supplier_id"))
                    and link["valid_from"] <= po["expected_arrival_date"] < link["valid_to"]
                    for link in data["item_suppliers"]), "Missing supply link")
    for k, table in SCHEMA.items():
        for column, target, _ in table.foreign_keys:
            for row in data[k]:
                if row[column] is None:
                    continue
                parent = index[target][row[column]]
                if "plant_id" in row and "plant_id" in parent:
                    require(row["plant_id"] == parent["plant_id"], "Cross-plant reference")
    init.validate_scenarios(data, init.load("scenarios/scenarios.json"), init.load("scenarios/oracle.json"))
    cases = init.load("scenarios/april.json")
    for code, request in cases["inputs"].items():
        result = scenarios.april_balance(data, request, protect_safety=False)
        expected = cases["oracle_before_substitution"][code]
        require(result == {**expected, "gaps": {key: Decimal(v) for key, v in expected["gaps"].items()}},
                "Unexpected April shortage")


def compile_package():
    base, manifest, ttl, index, _, _ = foundation.preview()
    manifest["facts"] = [name for name in SCHEMA if name in manifest["facts"] or name in {
        "finished_items", "component_items", "operation_dependencies", "wo_bom_freeze", "purchase_eta_history"}]
    manifest["observation"]["batch"] = "t04-sc-p2-mixed-v2"
    data, april_keys = rows(manifest, base["status_corrections_at_cutoff"])
    check(data, manifest["facts"], manifest["observation"])
    require(sum(map(len, april_keys.values())) == 185, "Incomplete April scope")
    graph = init.project(data, manifest, tables=SCHEMA)
    init.validate_graph(graph, data, Graph().parse(data=ttl, format="turtle"))
    old = init.load("package/graph_data/projection.json")
    for kind in ("nodes", "relationships"):
        current = {row["iri"]: row for row in graph[kind]}
        require(all(current.get(row["iri"]) == row for row in old[kind]), "Unexpected June graph change")
    mappings = foundation_catalog(manifest, extended=True)
    resources = init.resource_catalog(manifest, tables=SCHEMA)
    facts = manifest["facts"]
    tables = {name for group in mappings.values() if group["kind"] == "RELATIONAL" for name in group["tables"]}
    require(tables == set(facts), "Unmapped fact table")
    metadata, _ = init.migration_plan(init.MODULE / "scripts/migrations", workbench=True)
    files = {
        "ontology/" + v1_3.MEMBER: ttl,
        "graph_data/projection.json": init.json_bytes(graph),
        "graph_data/neo4j-parameters.json": init.json_bytes(init.statements(graph)),
        "mappings/catalog.json": init.json_bytes(mappings),
        "metadata/resources.json": init.json_bytes(resources),
        "knowledge/workbench.json": init.json_bytes(forms(base["model"]["package_sha256"])),
        "knowledge/rules.json": init.json_bytes(rules(base["model"]["package_sha256"])),
        "knowledge/metrics.json": init.json_bytes(templates(base["model"]["package_sha256"], mappings)),
        "business_data/april-keys.json": init.json_bytes(april_keys),
        "metadata/empty-schema-plan.json": init.json_bytes(metadata),
        "scenarios/june.json": init.json_bytes(init.load("scenarios/scenarios.json")),
        "scenarios/june-oracle.json": init.json_bytes(init.load("scenarios/oracle.json")),
        "scenarios/april.json": init.json_bytes(init.load("scenarios/april.json")),
    }
    for role, names in (("source", tuple(SCHEMA)), ("facts", facts)):
        schema = manifest["schemas"][role]
        ddl = init.ddl(schema, names, facts, tables=SCHEMA)
        files[f"business_data/{role}-schema.sql"] = (ddl.rstrip("\n") + "\n").encode()
        files[f"business_data/{role}-seed.sql"] = init.seed_sql(schema, names, data, tables=SCHEMA).encode()
    june_observation = manifest.pop("observation")
    batch = june_observation.pop("batch")
    manifest.update(state="REPRODUCIBLE_INPUT", application="SEE_DEPLOYMENT_RECORD", knowledge="WORKBENCH_INPUTS",
                    batch=batch,
                    model=base["model"], april_input_sha256=april.SOURCE_HASH,
                    graph_sources=list(LABELS), projection_sha256=graph["projection_sha256"],
                    slices={"april": {"plant": april.PLANT, "observed_at": april.AS_OF,
                                      "keys": "business_data/april-keys.json", "timezone_assumption": "UTC"},
                            "june": {"plants": ["P-N", "P-S"], "observation": june_observation,
                                     "fulfilment_cutoff": "2026-07-02 00:00:00"}},
                    source_rows={k: len(v) for k, v in data.items()},
                    files={k: init.digest(v) for k, v in files.items()})
    files["manifest.json"] = init.json_bytes(manifest)
    return files, manifest, data, graph, mappings, index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preview", "prepare", "check"))
    args = parser.parse_args()
    files, manifest, data, graph, *_ = compile_package()
    print("source", len(data), sum(map(len, data.values())), "facts", len(manifest["facts"]),
          sum(len(data[t]) for t in manifest["facts"]), "graph", len(graph["nodes"]), len(graph["relationships"]))
    if args.command == "preview":
        for code, request in init.load("scenarios/april.json")["inputs"].items():
            print(code, json.dumps({
                "reference_before_substitution": scenarios.april_balance(data, request, protect_safety=False),
                "protected_finished_and_spot": scenarios.april_balance(data, request, protect_safety=True),
                "commitment": "UNVERIFIED",
            }, default=str))
    elif args.command == "prepare":
        print(init.write_output(OUTPUT, files))
    elif args.command == "check":
        require(init.compare_output(OUTPUT, files), "Package differs from checked inputs")
        print("OFFLINE_MATCH")


if __name__ == "__main__":
    main()
