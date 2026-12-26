"""Project a bounded, versioned Neo4j graph from the same source seed as MySQL."""

from collections import defaultdict
from hashlib import sha256
import json
from urllib.parse import quote

from ..business_data.schema import TABLES
from ..ontology.v1_2 import SC


INSTANCE_NS = "https://example.invalid/t04/supply-chain/"  # review candidate; shared A5 identity
LABELS = {
    "plants": "Plant", "storage_locations": "StorageLocation", "items": "Item",
    "customers": "Customer", "customer_contracts": "CustomerContract", "suppliers": "Supplier",
    "item_suppliers": "ItemSupplier", "quality_certifications": "QualityCertification",
    "bom_headers": "BOMHeader", "bom_items": "BOMLevel", "bom_alternatives": "AlternativeItem",
    "work_centers": "WorkCenter", "work_center_setup_matrix": "SetupTimeMatrix",
    "routings": "Routing", "routing_operations": "OperationTemplate",
    "routing_alternatives": "RoutingAlternative", "routing_operation_dependencies": "RoutingTemplateDependency",
}

# source table, join field, target table, semantic relationship, direction from source row
RELATIONS = (
    ("storage_locations", "plant_id", "plants", "storage_plant", True),
    ("customer_contracts", "customer_id", "customers", "contract_customer", True),
    ("customer_contracts", "item_id", "items", "contract_item", True),
    ("customer_contracts", "plant_id", "plants", "applicable_plant", True),
    ("item_suppliers", "supplier_id", "suppliers", "qualification_supplier", True),
    ("item_suppliers", "item_id", "items", "qualification_item", True),
    ("item_suppliers", "plant_id", "plants", "applicable_plant", True),
    ("quality_certifications", "qualification_id", "item_suppliers", "certification_for", True),
    ("bom_headers", "item_id", "items", "has_bom_header", False),
    ("bom_headers", "plant_id", "plants", "applicable_plant", True),
    ("bom_items", "bom_id", "bom_headers", "contains_bom_line", False),
    ("bom_items", "component_item_id", "items", "child_item", True),
    ("bom_alternatives", "bom_line_id", "bom_items", "has_line_alternative", False),
    ("bom_alternatives", "alternate_item_id", "items", "alt_item_ref", True),
    ("bom_alternatives", "plant_id", "plants", "applicable_plant", True),
    ("work_centers", "plant_id", "plants", "applicable_plant", True),
    ("work_center_setup_matrix", "wc_id", "work_centers", "setup_matrix", False),
    ("work_center_setup_matrix", "from_item_id", "items", "setup_from_item", True),
    ("work_center_setup_matrix", "to_item_id", "items", "setup_to_item", True),
    ("routings", "item_id", "items", "routing_item", True),
    ("routings", "plant_id", "plants", "applicable_plant", True),
    ("routing_operations", "routing_id", "routings", "routing_operations", False),
    ("routing_operations", "wc_id", "work_centers", "template_resource", True),
    ("routing_alternatives", "routing_id", "routings", "main_route", True),
    ("routing_alternatives", "alternative_routing_id", "routings", "alternative_route", True),
    ("routing_operation_dependencies", "routing_id", "routings", "template_dependency_route", True),
    ("routing_operation_dependencies", "predecessor_id", "routing_operations", "template_predecessor", True),
    ("routing_operation_dependencies", "successor_id", "routing_operations", "template_successor", True),
)


def iri(label, key):
    return INSTANCE_NS + label + "/" + quote(key, safe="")


def project(data, manifest, *, tables=TABLES):
    dataset, batch = manifest["version"], manifest["observation"]["batch"]
    nodes, edges = [], []
    for table, kind in LABELS.items():
        key = tables[table].key
        for row in data[table]:
            labels = [kind]
            if table == "items":
                labels += [label for field, label in (("is_finished", "FinishedItem"), ("is_component", "ComponentItem"))
                           if row[field]]
            props = {column.name: (str(row[column.name]) if column.sql_type.startswith("DECIMAL")
                                   else row[column.name]) for column in tables[table].columns
                     if row[column.name] is not None}
            nodes.append({"iri": iri(kind, row[key]), "labels": labels, "source": {"table": table, "key": row[key]},
                          "properties": props})
    for table, column, target, predicate, forwards in RELATIONS:
        for row in data[table]:
            key = row[TABLES[table].key]
            endpoints = (iri(LABELS[table], key), iri(LABELS[target], row[column]))
            start, end = endpoints if forwards else endpoints[::-1]
            edges.append({"iri": iri("edge/" + predicate + "/" + table, key), "start": start, "end": end,
                          "type": predicate, "predicate": str(SC[predicate]), "table": table, "key": key})
    graph = {"dataset": dataset, "batch": batch, "model_version": manifest["ontology"]["version"],
             "nodes": nodes, "relationships": edges}
    canonical = json.dumps(graph, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return {**graph, "projection_sha256": sha256(canonical).hexdigest()}


def statements(graph):
    """Export a bounded parameterized plan. Run schema before one atomic data transaction in LOCAL."""
    grouped_nodes, grouped_edges = defaultdict(list), defaultdict(list)
    for node in graph["nodes"]:
        grouped_nodes[tuple(node["labels"])].append({"iri": node["iri"], "properties": node["properties"]})
    for edge in graph["relationships"]:
        grouped_edges[edge["type"]].append({key: edge[key] for key in ("iri", "start", "end", "table", "key")})
    metadata = {key: graph[key] for key in ("dataset", "batch", "model_version", "projection_sha256")}
    commands = []
    for labels, rows in sorted(grouped_nodes.items()):
        if any(label not in {*LABELS.values(), "FinishedItem", "ComponentItem"} for label in labels):
            raise ValueError("Unexpected graph node type")
        labels_pattern = ":".join(labels)
        commands.append({"query": "UNWIND $rows AS row "
                         "MERGE (n:T04SupplyChain {iri: row.iri}) "
                         "ON CREATE SET n.projection_sha256 = $projection_sha256 "
                         "WITH n, row WHERE n.projection_sha256 = $projection_sha256 SET n += row.properties "
                         f"SET n:{labels_pattern}, n.dataset = $dataset, n.batch = $batch, "
                         "n.model_version = $model_version RETURN count(n) AS applied",
                         "parameters": {"rows": rows, **metadata}, "expected": len(rows)})
    for edge_type, rows in sorted(grouped_edges.items()):
        if edge_type not in {rel[3] for rel in RELATIONS}:
            raise ValueError("Unexpected graph edge type")
        commands.append({"query": "UNWIND $rows AS row "
                         "MATCH (a:T04SupplyChain {iri: row.start}), (b:T04SupplyChain {iri: row.end}) "
                         f"MERGE (a)-[r:{edge_type} {{iri: row.iri}}]->(b) "
                         "ON CREATE SET r.projection_sha256 = $projection_sha256 "
                         "WITH r, row WHERE r.projection_sha256 = $projection_sha256 "
                         "SET r.dataset = $dataset, r.batch = $batch, r.model_version = $model_version, "
                         "r.source_table = row.table, r.source_key = row.key RETURN count(r) AS applied",
                         "parameters": {"rows": rows, **metadata}, "expected": len(rows)})
    return {
        "schema": [{"query": "CREATE CONSTRAINT t04_supply_chain_iri IF NOT EXISTS "
                    "FOR (n:T04SupplyChain) REQUIRE n.iri IS UNIQUE",
                    "parameters": {}}], "transaction": commands,
    }


def stage_graph(tx, plan):
    """LOCAL hook: accepts a caller-owned approved write transaction, and never commits it."""
    for command in plan["transaction"]:
        record = tx.run(command["query"], command["parameters"]).single(strict=True)
        if record["applied"] != command["expected"]:
            raise ValueError("Graph match count differs; abort and roll back the whole data transaction")
