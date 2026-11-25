"""Fixed BE-04 transformation from approved business keys to an instance graph."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import quote

from . import mysql_plan as mysql

ROOT = Path(__file__).resolve().parents[3]
MODEL_FILE = "backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
MODEL_SHA256 = "e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3"
ONTOLOGY = "urn:enterprise-cognitive-platform:supply-chain#SupplyChainOntology"
SEMANTIC = ONTOLOGY.rsplit("#", 1)[0] + "#"
VERSION = "be04-graph-v1"
INSTANCE = f"urn:enterprise-cognitive-platform:demo:{mysql.SOURCE}:"
MAX_SOURCE_ROWS = 20_000
KEYS = {
    "customers": "customer_id", "suppliers": "supplier_id", "finished_items": "item_id",
    "component_items": "item_id", "work_centers": "wc_id", "bom_headers": "bom_id",
    "bom_items": "bom_item_id", "bom_alternatives": "alt_id", "item_suppliers": "id",
    "routings": "routing_id", "routing_operations": "routing_op_id", "routing_alternatives": "id",
    "routing_operation_dependencies": "dependency_id", "work_center_setup_matrix": "setup_id",
}
_CYPHER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_COLUMN = re.compile(r"[a-z][a-z0-9_]{0,63}")
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def configuration(source_refs):
    path = Path(__file__).with_name("neo4j_mapping.json")
    raw = path.read_bytes()
    mapping = json.loads(raw)
    if (mapping["version"] != VERSION or mapping["source_database"] != mysql.SOURCE
            or mapping["model_file"] != MODEL_FILE or mapping["model_sha256"] != MODEL_SHA256
            or mapping["ontology"] != ONTOLOGY or mapping["model_version"] != "1.1.0"
            or sha256((ROOT / MODEL_FILE).read_bytes()).hexdigest() != MODEL_SHA256
            or mapping["tables"].keys() != KEYS.keys()):
        raise mysql.PlanError("GRAPH_MAPPING_OR_MODEL_DIFFERS")
    for table, key in KEYS.items():
        definition = mapping["tables"][table]
        if (definition["key"] != key or key not in definition["columns"]
                or not all(_COLUMN.fullmatch(column) for column in definition["columns"])):
            raise mysql.PlanError("INVALID_GRAPH_MAPPING", table)
    if not all(_CYPHER.fullmatch(node["label"]) for node in mapping["nodes"].values()):
        raise mysql.PlanError("INVALID_GRAPH_LABEL")
    if not all(_CYPHER.fullmatch(kind) for kind in mapping["relationships"]):
        raise mysql.PlanError("INVALID_GRAPH_RELATIONSHIP")
    refs = json.loads(source_refs.read_text(encoding="utf-8"))["source_resource_ids"]
    if (refs.keys() != KEYS.keys() or not all(isinstance(value, str) and _REF.fullmatch(value) for value in refs.values())
            or len(set(refs.values())) != len(refs)):
        raise mysql.PlanError("INVALID_GRAPH_SOURCE_RESOURCE_IDS")
    return mapping, refs, sha256(raw).hexdigest()


def read_tables(connection, mapping):
    connection.start_transaction(isolation_level="REPEATABLE READ", consistent_snapshot=True, readonly=True)
    _, version, _ = mysql.connection_facts(connection, mysql.SOURCE)
    result = {}
    remaining = MAX_SOURCE_ROWS
    with connection.cursor(buffered=True) as cursor:
        for table, key in KEYS.items():
            columns = mapping["tables"][table]["columns"]
            cursor.execute(
                """SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION""",
                (mysql.SOURCE, table),
            )
            found = {name: {"type": dtype, "nullable": nullable == "YES"} for name, dtype, nullable in cursor.fetchall()}
            if found != columns:
                raise mysql.PlanError("GRAPH_SOURCE_SCHEMA_DIFFERS", table)
            qualified = mysql.qualified(mysql.SOURCE, table)
            cursor.execute(f"SELECT COUNT(*), COUNT(DISTINCT {mysql.quoted(key)}) FROM {qualified}")
            count, distinct = cursor.fetchone()
            if count != distinct:
                raise mysql.PlanError("INVALID_BUSINESS_KEY", table)
            if count > remaining:
                raise mysql.PlanError("GRAPH_SOURCE_ROW_LIMIT", table)
            remaining -= count
            names = ", ".join(mysql.quoted(column) for column in columns)
            cursor.execute(f"SELECT {names} FROM {qualified} ORDER BY CAST({mysql.quoted(key)} AS BINARY)")
            result[table] = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
            if count != len(result[table]):
                raise mysql.PlanError("GRAPH_SOURCE_CHANGED", table)
    return version, result


def _key(value, table):
    if not isinstance(value, str) or not value or value != value.strip() or any(ord(char) < 32 for char in value):
        raise mysql.PlanError("INVALID_BUSINESS_KEY", table)
    return value


def _typed(value, definition, table):
    kind = definition["type"]
    if value is None and definition["nullable"]:
        return None
    if kind.startswith("decimal(") and type(value) is Decimal and value.is_finite():
        return format(value, "f")
    if kind == "date" and type(value) is date:
        return value
    if kind == "int" and type(value) is int:
        return value
    if kind == "tinyint(1)" and type(value) is int and value in (0, 1):
        return bool(value)
    if (kind.startswith("varchar(") or kind == "json") and isinstance(value, str):
        return value
    raise mysql.PlanError("INVALID_GRAPH_SOURCE_VALUE", table)


def instance_id(table, key, role=None):
    base = INSTANCE + table + ":" + quote(key, safe="")
    return base + ":" + role if role else base


def _json_value(value):
    if isinstance(value, date):
        return {"date": value.isoformat()}
    raise TypeError("Unsupported graph value")


def digest(nodes, edges):
    payload = json.dumps({"nodes": nodes, "edges": edges}, ensure_ascii=False, sort_keys=True,
                         default=_json_value, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class InstanceGraph:
    mapping: dict
    refs: dict
    mapping_sha256: str
    nodes: dict = field(default_factory=dict)
    edges: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)
    source_counts: dict = field(default_factory=dict)

    @property
    def fingerprint(self):
        return digest(self.nodes, self.edges)

    @property
    def blocked(self):
        return any(issue["blocking"] for issue in self.issues)

    def stats(self):
        invalid = {(issue["table"], issue["key"]) for issue in self.issues if issue["blocking"]}
        result = {table: {"table": table, "key": key, "input": self.source_counts[table], "nodes": 0, "edges": 0,
                          "rejected": 0, "source_resource_id": self.refs[table]} for table, key in KEYS.items()}
        for table, _ in invalid:
            result[table]["rejected"] += 1
        for artifact, name in ((self.nodes, "nodes"), (self.edges, "edges")):
            for record in artifact.values():
                result[record["properties"]["source_table"]][name] += 1
        return [dict(row, mapped=row["input"] - row["rejected"]) for row in result.values()]

    def issue(self, table, key, column, code, *, candidates=(), blocking=True):
        self.issues.append({"table": table, "key": key, "column": column, "code": code,
                            "candidates": list(candidates), "blocking": blocking})

    def provenance(self, table, key):
        return {"source_database": mysql.SOURCE, "source_table": table,
                "source_key_name": KEYS[table], "source_key": key, "source_resource_id": self.refs[table],
                "model_iri": ONTOLOGY, "model_version": self.mapping["model_version"], "model_sha256": MODEL_SHA256,
                "mapping_version": VERSION, "mapping_sha256": self.mapping_sha256}

    def node(self, kind, key, data, *, extra=None):
        definition = self.mapping["nodes"][kind]
        table = definition["table"]
        identity = instance_id(table, key, definition.get("role"))
        properties = {**self.provenance(table, key), "instance_id": identity}
        if definition["class"] is not None:
            properties["class_iri"] = SEMANTIC + definition["class"]
        properties.update({name: data[column] for name, column in definition["fields"].items()
                           if data[column] is not None})
        if extra:
            properties.update(extra)
        node = {"labels": sorted(("BE04Entity", definition["label"])), "properties": properties}
        if identity in self.nodes and self.nodes[identity] != node:
            raise mysql.PlanError("GRAPH_IDENTITY_COLLISION", table)
        self.nodes[identity] = node
        return identity

    def edge(self, kind, table, key, start, end, *, extra=None):
        if start is None or end is None:
            return
        identity = instance_id(table, key, "edge-" + kind.lower())
        properties = {**self.provenance(table, key), "edge_id": identity}
        term = self.mapping["relationships"][kind]
        if term is not None:
            properties["property_iri"] = SEMANTIC + term
        if extra:
            properties.update({name: value for name, value in extra.items() if value is not None})
        edge = {"type": kind, "start": start, "end": end, "properties": properties}
        if identity in self.edges and self.edges[identity] != edge:
            raise mysql.PlanError("GRAPH_IDENTITY_COLLISION", table)
        self.edges[identity] = edge


def transform(mapping, refs, mapping_sha256, source):
    if source.keys() != KEYS.keys():
        raise mysql.PlanError("INVALID_GRAPH_TABLE_SET")
    graph = InstanceGraph(mapping, refs, mapping_sha256, source_counts={table: len(rows) for table, rows in source.items()})
    data = {}
    for table, key_column in KEYS.items():
        columns = mapping["tables"][table]["columns"]
        table_data = {}
        for row in source[table]:
            if columns.keys() != row.keys():
                raise mysql.PlanError("INVALID_GRAPH_SOURCE_COLUMNS", table)
            key = _key(row[key_column], table)
            if key in table_data:
                raise mysql.PlanError("INVALID_BUSINESS_KEY", table)
            table_data[key] = {column: _typed(row[column], definition, table) for column, definition in columns.items()}
        data[table] = table_data

    items = ("finished_items", "component_items")

    def endpoint(table, key, row, column, candidates, *, optional=False):
        ref = row[column]
        if ref is None and optional:
            graph.issue(table, key, column, "OPTIONAL_REFERENCE_NOT_SET", candidates=candidates, blocking=False)
            return None
        targets = [destination for destination in candidates if ref in data[destination]]
        if len(targets) == 1:
            return instance_id(targets[0], ref)
        graph.issue(table, key, column, "AMBIGUOUS_REFERENCE" if targets else "MISSING_REFERENCE", candidates=candidates)
        return None

    for table, kind in (("customers", "customer"), ("finished_items", "finished"), ("component_items", "component")):
        for key, row in data[table].items():
            graph.node(kind, key, row)
    for key, row in data["suppliers"].items():
        owner = graph.node("supplier", key, row)
        graph.edge("SUPPLY_LEAD_TIME", "suppliers", key, owner, graph.node("lead_time", key, row))
        graph.edge("DELIVERY_PERFORMANCE", "suppliers", key, owner, graph.node("delivery", key, row))
    for key, row in data["work_centers"].items():
        owner = graph.node("center", key, row)
        graph.edge("CAPACITY_MODEL", "work_centers", key, owner, graph.node("capacity", key, row))

    _build_bom(graph, data, endpoint, items)
    _build_routings(graph, data, endpoint)
    _build_setup(graph, data, endpoint, items)
    return graph


def _build_bom(graph, data, endpoint, items):
    parent_by_header = {}
    for key, row in data["bom_headers"].items():
        header = graph.node("header", key, row)
        parent = endpoint("bom_headers", key, row, "parent_item_id", items)
        parent_by_header[key] = parent
        graph.edge("BE04_BOM_FOR_PARENT", "bom_headers", key, header, parent)
    for key, row in data["bom_items"].items():
        header = endpoint("bom_items", key, row, "bom_id", ("bom_headers",))
        child = endpoint("bom_items", key, row, "child_item_id", ("component_items",))
        if header is None:
            continue
        header_key = row["bom_id"]
        level = graph.node("bom_level", key, {**data["bom_headers"][header_key], **row},
                           extra={"header_source_key": header_key, "header_source_resource_id": graph.refs["bom_headers"]})
        parent = parent_by_header[header_key]
        if parent is None:
            graph.issue("bom_items", key, "bom_id", "INVALID_HEADER_PARENT", candidates=items)
        graph.edge("BE04_HAS_LEVEL", "bom_items", key, header, level)
        graph.edge("PARENT_ITEM", "bom_items", key, level, parent)
        graph.edge("CHILD_ITEM", "bom_items", key, level, child)
    for key, row in data["bom_alternatives"].items():
        level = endpoint("bom_alternatives", key, row, "bom_item_id", ("bom_items",))
        alternate = endpoint("bom_alternatives", key, row, "alt_item_id", ("component_items",))
        if level is not None and level not in graph.nodes:
            graph.issue("bom_alternatives", key, "bom_item_id", "INVALID_LEVEL", candidates=("bom_items",))
            level = None
        node = graph.node("alternative", key, row)
        graph.edge("ALTERNATIVE_ITEMS", "bom_alternatives", key, level, node)
        graph.edge("ALT_ITEM_REF", "bom_alternatives", key, node, alternate)
    for key, row in data["item_suppliers"].items():
        component = endpoint("item_suppliers", key, row, "item_id", ("component_items",))
        supplier = endpoint("item_suppliers", key, row, "supplier_id", ("suppliers",))
        graph.edge("BE04_SUPPLIED_BY", "item_suppliers", key, component, supplier, extra={"is_primary": row["is_primary"]})


def _build_routings(graph, data, endpoint):
    for key, row in data["routings"].items():
        routing = graph.node("routing", key, row)
        item = endpoint("routings", key, row, "item_id", ("finished_items",))
        center = endpoint("routings", key, row, "bottleneck_wc_id", ("work_centers",))
        graph.edge("ROUTING_ITEM_REF", "routings", key, routing, item)
        graph.edge("BOTTLENECK_WC", "routings", key, routing, center)
        if row["critical_path_ops"] is not None:
            graph.issue("routings", key, "critical_path_ops", "OPERATION_VS_TEMPLATE_OPEN", blocking=False)
    for key, row in data["routing_operations"].items():
        template = graph.node("template", key, row)
        routing = endpoint("routing_operations", key, row, "routing_id", ("routings",))
        center = endpoint("routing_operations", key, row, "wc_id", ("work_centers",))
        graph.edge("ROUTING_OPERATIONS", "routing_operations", key, routing, template)
        graph.edge("TEMPLATE_WC_REF", "routing_operations", key, template, center)
    for key, row in data["routing_alternatives"].items():
        main = endpoint("routing_alternatives", key, row, "routing_id", ("routings",))
        alternate = endpoint("routing_alternatives", key, row, "alternative_routing_id", ("routings",))
        graph.edge("ALTERNATIVE_ROUTINGS", "routing_alternatives", key, main, alternate,
                   extra={"applicability_condition": row["applicability_condition"]})
    table = "routing_operation_dependencies"
    for key, row in data[table].items():
        predecessor = endpoint(table, key, row, "predecessor_routing_op_id", ("routing_operations",))
        successor = endpoint(table, key, row, "routing_op_id", ("routing_operations",))
        graph.edge("BE04_TEMPLATE_PRECEDES", table, key, predecessor, successor,
                   extra={"overlap_percentage": row["overlap_percentage"]})


def _build_setup(graph, data, endpoint, items):
    table = "work_center_setup_matrix"
    for key, row in data[table].items():
        center = endpoint(table, key, row, "wc_id", ("work_centers",))
        start = endpoint(table, key, row, "from_item_id", items, optional=True)
        end = endpoint(table, key, row, "to_item_id", items, optional=True)
        transition = graph.node("transition", key, row)
        if center is not None:
            center_key = row["wc_id"]
            matrix = graph.node("matrix", center_key, {})
            graph.edge("SETUP_MATRIX", "work_centers", center_key, center, matrix)
            graph.edge("BE04_HAS_TRANSITION", table, key, matrix, transition)
        graph.edge("BE04_FROM_ITEM", table, key, transition, start)
        graph.edge("BE04_TO_ITEM", table, key, transition, end)
