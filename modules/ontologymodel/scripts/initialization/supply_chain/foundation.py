"""Supply-chain P2-1. Compile review inputs in memory, without publishing or applying them."""
import json

from rdflib import Graph, OWL, RDF

from . import initialize as init
from .mappings.foundation import foundation_catalog
from .ontology import v1_3
from .validation import scenarios
from .validation.checks import require


def model():
    baseline = (init.ROOT / "package/ontology" / init.MEMBER).read_bytes()
    require(init.digest(baseline) == "b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952",
            "Unexpected 1.2.0 ontology")
    graph = v1_3.build_ontology(baseline)
    init.validate_ontology(Graph().parse(data=baseline, format="turtle"), graph)
    ttl = init.canonical_turtle(graph)
    key = init.Version(init.Model("supply-chain", "supply-chain"), v1_3.VERSION)
    limits = init.Limits()
    members, fingerprint, stage = init.package((init.Member(v1_3.MEMBER, ttl),), limits)
    levels, index = init.inspect_version(key, members, stage, limits)
    return graph, ttl, index, {
        "version": key.version, "member": v1_3.MEMBER, "member_sha256": init.digest(ttl),
        "package_sha256": fingerprint, "triples": len(graph), "levels": [level["status"] for level in levels],
        "types": {str(t).split("#")[-1]: len(set(graph.subjects(RDF.type, t)))
                  for t in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty)},
    }


def check_baseline(data, facts):
    coverage = init.load("package/business_data/coverage.json")
    require(init.digest(init.json_bytes(coverage)) == "77374fa0a67bf438b5f250762a1fcd108b69a1428c4b49b3312785384d4e194d",
            "Unexpected baseline coverage")
    require(data.keys() == coverage["source_tables"].keys(), "Incomplete fixture")
    for table, spec in coverage["source_tables"].items():
        rows = sorted(data[table], key=lambda row: row[init.TABLES[table].key])
        require(init.digest(init.json_bytes(rows)) == spec["source"]["content_sha256"]
                and ("facts" in spec) == (table in facts)
                and (table not in facts or spec["source"] == spec["facts"]), f"Source drift: {table}")


def fulfilment_changes(data, cutoff):
    selected = scenarios.latest_commitments(data)
    changes = []
    for row in data["customer_orders"]:
        key = row["order_id"]
        commitment = selected[key]
        actual = commitment["actual_delivery_date"]
        if actual and actual < cutoff and row["status"] == "OPEN":
            require((row["quantity"], row["unit"]) == (commitment["committed_qty"], commitment["quantity_unit"]),
                    "Partial fulfilment requires separate evidence")
            changes.append(key)
    return changes


def plan_input(data, observation, work_order, frozen):
    """Replay one released order. Accept the need date and frozen paths independently."""
    wo = next(r for r in data["production_orders"] if r["prod_order_id"] == work_order)
    order = next(r for r in data["customer_orders"] if r["order_id"] == wo["order_id"])
    require(order["created_at"] <= observation["instant"].replace("T", " ").removesuffix("Z")
            and all(order[k] == wo[k] for k in ("item_id", "plant_id", "unit"))
            and wo["status"] == "RELEASED" and frozen and frozen.get(()) == wo["bom_id"], "Invalid planning snapshot")
    request = dict(item=wo["item_id"], quantity=wo["quantity"], unit=wo["unit"], plant=wo["plant_id"],
                   at=observation["demand_date"])
    paths = []
    totals = scenarios.leaf_demand(data, request, frozen=frozen, contributions=paths)
    templates = {r["routing_operation_id"] for r in data["routing_operations"] if r["routing_id"] == wo["routing_id"]}
    actual = {r["routing_operation_id"] for r in data["operations"] if r["prod_order_id"] == work_order}
    require(actual <= templates, "Unexpected operation")
    # A missing or overlapping measurement must never select or invalidate a frozen version.
    dated = scenarios.bom_versions(data, wo["item_id"], wo["plant_id"], observation["demand_date"])
    return {"request": request, "order": wo["order_id"], "work_order": work_order,
            "frozen_versions": [{"path": path, "bom_id": key} for path, key in sorted(frozen.items())],
            "dated_roots": dated, "root_differs": dated != [wo["bom_id"]],
            "uncovered_operations": sorted(templates - actual), "totals": totals, "paths": paths}


def graph_action(candidate, existing):
    """Compare complete exports, never trust the stored checksum alone. None means unknown."""
    require(existing is not None, "Missing graph inventory")
    for graph in (candidate, existing):
        raw = {k: v for k, v in graph.items() if k != "projection_sha256"}
        checksum = init.digest(json.dumps(raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())
        require(checksum == graph["projection_sha256"], "Graph content drift")
    require(candidate == existing, "Graph replacement requires approval")
    return "REUSE"


def preview():
    previous = init.load("manifest.json")
    manifest = {key: previous[key] for key in ("facts", "schemas", "graph")}
    manifest.update(version="2.0.0", ontology=dict(domain="supply-chain", model="supply-chain", version=v1_3.VERSION),
                    observation={**previous["observation"], "batch": "t04-sc-20260601-v2"})
    ontology, ttl, index, info = model()
    data = init.build_rows(manifest["observation"])
    check_baseline(data, manifest["facts"])
    changes = fulfilment_changes(data, "2026-07-02")
    require(set(changes) == {"SO-006", "SO-007"}, "Unexpected fulfilment changes")
    for order in data["customer_orders"]:
        if order["order_id"] in changes:
            order["status"] = "DELIVERED"
    init.validate_source(data, manifest["facts"])
    oracle = init.load(previous["oracle"])
    require(init.digest(init.json_bytes(oracle)) == previous["oracle_sha256"]
            == "5aea27c26b255556530e0176475fb5edeae2a4cbed9dac158bbc3144ba0bb915", "Independent oracle changed")
    init.validate_scenarios(data, init.load(previous["scenarios"]), oracle)
    plan = plan_input(data, manifest["observation"], "WO-01", {(): "BH-01", ("BL-01",): "BH-02"})
    require(plan["totals"] == oracle["SC-04"]["leaves"], "Frozen demand differs from the reference fixture")
    graph = init.project(data, manifest)
    init.validate_graph(graph, data, ontology)
    old_graph = init.load("package/graph_data/projection.json")
    require(all(old_graph[k] == graph[k] for k in ("nodes", "relationships")), "Business graph changes need review")
    metadata, _ = init.migration_plan(init.MODULE / "scripts/migrations", workbench=True)
    require(metadata["table_count"] == 35, "Metadata migration inventory changed")
    resources = init.resource_catalog(manifest)
    mappings = foundation_catalog(manifest)
    report = {
        "scope": "OFFLINE_ONLY", "application": "NOT_RUN", "version": manifest["version"], "model": info,
        "source_tables": len(data), "source_rows": sum(map(len, data.values())),
        "facts_tables": len(manifest["facts"]), "facts_rows": sum(len(data[t]) for t in manifest["facts"]),
        "status_corrections_at_cutoff": changes, "planning_fixture": plan,
        "resources_in_inventory": len(resources["resources"]),
        "metadata_tables_empty_schema": metadata["table_count"], "batch": graph["batch"],
        "nodes": len(graph["nodes"]), "edges": len(graph["relationships"]), "projection": graph["projection_sha256"],
        "same_as_legacy_projection": graph == old_graph, "mapping_groups": list(mappings),
    }
    return report, manifest, ttl, index, graph, mappings


if __name__ == "__main__":
    print(json.dumps(preview()[0], indent=2, default=str))
