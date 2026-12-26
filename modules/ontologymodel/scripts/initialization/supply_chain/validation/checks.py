"""Validations for the offline source package and its compiled projections."""

import re
from datetime import date, datetime, time
from decimal import Decimal
from graphlib import TopologicalSorter
from hashlib import sha256
from itertools import combinations

from rdflib import OWL, RDF, RDFS

from ..business_data.schema import TABLES
from ..graph_data.projection import LABELS, RELATIONS, iri
from ..ontology.v1_2 import DOMAIN_CHANGES, RANGE_CHANGES, SC
from . import scenarios as use


def require(condition, message):
    if not condition:
        raise ValueError(message)


def is_valid(value, column):
    kind = column.sql_type
    if value is None:
        return column.nullable
    if kind.startswith("VARCHAR"):
        return isinstance(value, str) and 0 < len(value) <= int(kind[kind.index("(") + 1:-1])
    if kind == "INT":
        return type(value) is int
    if kind == "TINYINT(1)":
        return type(value) is int and value in (0, 1)
    if kind.startswith("DECIMAL"):
        digits, scale = map(int, kind[kind.index("(") + 1:-1].split(","))
        if type(value) not in (int, str) or not re.fullmatch(r"-?\d+(?:\.\d+)?", str(value)):
            return False
        number = Decimal(value)
        return number.as_tuple().exponent >= -scale and abs(number) < 10 ** (digits - scale)
    if kind == "JSON":
        return isinstance(value, (list, dict))
    parse = {"DATE": date, "DATETIME": datetime, "TIME": time}[kind]
    try:
        return parse.fromisoformat(value).isoformat().replace("T", " ") == value
    except (TypeError, ValueError):
        return False


def validate_layout(data, selected, tables):
    require(set(selected) <= data.keys() and len(set(selected)) == len(selected), "invalid fact whitelist")
    require(data.keys() == tables.keys(), "unexpected table inventory")
    index = {name: {row[tables[name].key]: row for row in rows} for name, rows in data.items()}
    for name, table in tables.items():
        rows = data[name]
        require(rows and len(index[name]) == len(rows), f"{name}: empty or duplicate key")
        for row in rows:
            require(tuple(row) == tuple(col.name for col in table.columns), f"{name}: invalid columns")
            for column in table.columns:
                require(is_valid(row[column.name], column), f"{name}.{column.name}: invalid value")
            for field, target, _ in table.foreign_keys:
                require(row[field] is None or row[field] in index[target], f"{name}.{field}: missing referenced key")
        for key in table.unique:
            require(len({tuple(row[name] for name in key) for row in rows}) == len(rows), f"{name}: duplicate {key}")
    return index


def validate_source(data, selected):
    index = validate_layout(data, selected, TABLES)
    for table in ("inventory", "purchase_orders", "inventory_inbound"):
        for row in data[table]:
            require(row["unit"] == index["items"][row["item_id"]]["base_unit"], f"{table}: invalid base unit")
            require(index["storage_locations"][row["storage_location"]]["plant_id"] == row["plant_id"],
                    f"{table}: storage belongs to a different plant")
    for row in data["inventory"]:
        require(0 <= row["reserved_qty"] <= row["on_hand_qty"] and
                row["available_qty"] == row["on_hand_qty"] - row["reserved_qty"], "inventory: invalid balances")
    outstanding = {}
    for row in data["inventory_inbound"]:
        purchase = index["purchase_orders"][row["source_id"]]
        require(row["source_type"] == "PO" and row["status"] in {"SHIPPED", "CONFIRMED", "CANCELLED"},
                "inbound: invalid purchase reference or status")
        require(all(purchase[field] == row[field] for field in (
            "item_id", "plant_id", "storage_location", "unit", "observed_at", "expected_arrival_date", "status",
        )), "inbound: purchase mismatch")
        balance = outstanding.setdefault(row["source_id"], Decimal(0))
        require(Decimal(row["quantity"]) >= 0, "inbound: negative purchase balance")
        outstanding[row["source_id"]] = balance + Decimal(row["quantity"])
        require(any(record["item_id"] == row["item_id"] and record["supplier_id"] == purchase["supplier_id"]
                    and record["plant_id"] == row["plant_id"] and record["status"] == "APPROVED"
                    and record["valid_from"] <= row["expected_arrival_date"] < record["valid_to"]
                    for record in data["item_suppliers"]), "purchase: missing active supply qualification")
    require(outstanding.keys() == index["purchase_orders"].keys(), "inbound: missing purchase coverage")
    for key, total in outstanding.items():
        purchase = index["purchase_orders"][key]
        require(Decimal(purchase["received_quantity"]) >= 0 and
                total == Decimal(purchase["ordered_quantity"]) - Decimal(purchase["received_quantity"]),
                "inbound: inconsistent purchase balance")
    for row in data["customer_orders"]:
        require(row["customer_grade"] in {"STRATEGIC", "STANDARD"}, "order: invalid grade snapshot")
        require(index["items"][row["item_id"]]["base_unit"] == row["unit"], "order: unit mismatch")
    for row in data["atp_commitments"]:
        order = index["customer_orders"][row["order_id"]]
        require(row["quantity_unit"] == order["unit"] and 0 < row["committed_qty"] <= order["quantity"],
                "commitment: incorrect quantity or unit")
    for row in data["production_orders"]:
        order = index["customer_orders"][row["order_id"]]
        day = row["planned_start"][:10]
        require(row["planned_start"] < row["planned_end"], "production: invalid plan window")
        for target, key in (("routings", "routing_id"), ("bom_headers", "bom_id")):
            version = index[target][row[key]]
            require((version["item_id"], version["plant_id"]) == (row["item_id"], row["plant_id"])
                    and (target == "bom_headers" or version["effective_from"] <= day < version["effective_to"]),
                    "production: invalid version snapshot")
        require(all(row[field] == order[field] for field in ("item_id", "plant_id", "unit"))
                and 0 < row["quantity"] <= order["quantity"], "production: incompatible order")
    for row in data["operations"]:
        route = index["production_orders"][row["prod_order_id"]]["routing_id"]
        require(index["routing_operations"][row["routing_operation_id"]]["routing_id"] == route,
                "operation: invalid route")
    for table, owner_table, field, scope in (
        ("operation_dependencies", "operations", "operation_id", "prod_order_id"),
        ("routing_operation_dependencies", "routing_operations", "routing_operation_id", "routing_id"),
    ):
        for row in data[table]:
            require(index[owner_table][row["predecessor_id"]][scope] == row[scope]
                    == index[owner_table][row["successor_id"]][scope], f"{table}: cross-parent dependency")
        sorter = TopologicalSorter()
        for row in data[table]:
            sorter.add(row["successor_id"], row["predecessor_id"])
        require(bool(tuple(sorter.static_order())), f"{owner_table}: invalid dependency topology")
    for table in ("bom_headers", "bom_alternatives", "customer_contracts", "item_suppliers", "quality_certifications"):
        for row in data[table]:
            start, stop = ("effective_from", "effective_to") if "effective_from" in row else ("valid_from", "valid_to")
            require(row[start] < row[stop], f"{table}: invalid effective interval")
    released = [row for row in data["bom_headers"] if row["status"] == "RELEASED"]
    for a, b in combinations(released, 2):
        require((a["item_id"], a["plant_id"]) != (b["item_id"], b["plant_id"])
                or max(a["effective_from"], b["effective_from"]) >= min(a["effective_to"], b["effective_to"]),
                "duplicate effective BOM")
    for row in data["bom_items"]:
        expected = index["items"][row["component_item_id"]]["base_unit"]
        require(expected == row["unit"] and Decimal(row["quantity_per"]) > 0 and Decimal(row["scrap_rate"]) >= 0,
                "invalid BOM line")
    for row in data["bom_alternatives"]:
        require(Decimal(row["substitution_ratio"]) > 0
                and row["unit"] == index["items"][row["alternate_item_id"]]["base_unit"],
                "alternative: incompatible quantity or unit")


def validate_graph(graph, data, ontology):
    actual = {node["iri"]: node for node in graph["nodes"]}
    require(len(actual) == len(graph["nodes"]), "duplicate graph node")
    rows = {(table, row[TABLES[table].key]): row for table in LABELS for row in data[table]}
    require({(node["source"]["table"], node["source"]["key"]) for node in actual.values()} == rows.keys(),
            "graph source coverage mismatch")
    for address, node in actual.items():
        table, key = node["source"]["table"], node["source"]["key"]
        require(address == iri(LABELS[table], key), "graph identity mismatch")
        for label in node["labels"]:
            require((SC[label], RDF.type, OWL.Class) in ontology, "unknown graph class")
        row = rows[table, key]
        require(all(str(row[name]) == str(value) for name, value in node["properties"].items())
                and {k for k, v in row.items() if v is not None} == set(node["properties"]),
                "graph source attributes mismatch")
    actual_edges = {(edge["table"], edge["key"], edge["type"]): edge for edge in graph["relationships"]}
    require(len(actual_edges) == len({edge["iri"] for edge in graph["relationships"]}) == len(graph["relationships"]),
            "duplicate graph relationship")
    for table, column, target, predicate, forwards in RELATIONS:
        require((SC[predicate], RDF.type, OWL.ObjectProperty) in ontology, "unknown graph relationship")
        # A scalar non-null FK proves one parent for each child, independent of sample size.
        foreign = (column, target, TABLES[target].key)
        require(foreign in TABLES[table].foreign_keys and
                not next(c for c in TABLES[table].columns if c.name == column).nullable,
                "unproven graph parent")
        for (source, key), row in rows.items():
            if source != table:
                continue
            edge = actual_edges.pop((table, key, predicate))
            left, right = (edge["start"], edge["end"]) if forwards else (edge["end"], edge["start"])
            require(left in actual and right in actual and
                    actual[left]["source"] == {"table": table, "key": key} and
                    actual[right]["source"] == {"table": target, "key": row[column]} and
                    edge["predicate"] == str(SC[predicate]), "graph endpoint/key/orientation mismatch")
    require(not actual_edges, "unexpected graph relationships")


def validate_ontology(old, new):
    for term_type in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty):
        require(set(old.subjects(RDF.type, term_type)) <= set(new.subjects(RDF.type, term_type)), "removed RDF term")
    for name, predicate, target in (
        *((name, RDFS.domain, SC.Item) for name in DOMAIN_CHANGES),
        *((name, RDFS.range, SC.Item) for name in RANGE_CHANGES),
    ):
        require(set(new.objects(SC[name], predicate)) == {target}, f"compound OWL constraint: {name}")
    for role in (SC.FinishedItem, SC.ComponentItem):
        require((role, RDFS.subClassOf, SC.Item) in new and not tuple(new.objects(role, OWL.disjointWith)),
                "incompatible item roles")
    require(set(old.objects(SC.unit, RDFS.domain)) == set(new.objects(SC.unit, RDFS.domain)), "changed order unit")
    require(not any(new.triples((None, OWL.imports, None))) and not set(new.subjects(RDF.type, OWL.NamedIndividual)),
            "external import or instance in candidate TTL")


def knowledge_order(knowledge, ontology):
    entries = {row["id"]: row for row in knowledge["assets"]}
    require(len(entries) == len(knowledge["assets"]), "duplicate knowledge IDs")
    require({row["category"] for row in entries.values()} ==
            {f"{kind}.{num}" for kind in ("B2", "B3") for num in range(1, 6)}, "incomplete category inventory")
    for row in entries.values():
        require(row["approval"] == "PENDING", "fabricated professional approval")
        if "semantic" in row:
            require((SC[row["semantic"]], RDF.type, OWL.Class) in ontology, "unknown knowledge class")
    graph = TopologicalSorter()
    for id_ in entries:
        graph.add(id_)
    for link in knowledge["dependencies"]:
        require(link["from"] in entries and link["to"] in entries and
                (link["necessity"] != "CONDITIONAL" or bool(link.get("condition"))), "invalid professional reference")
        graph.add(link["from"], link["to"])
    return list(graph.static_order())


def validate_scenarios(data, scenarios, oracle):
    ot = use.delivered_otd(data, scenarios["SC-01"])
    direct = use.direct_otd(data["metric_results"], scenarios["SC-01"], authorized_scope="P-N/STRATEGIC/2026-06")
    require(ot == {k: v for k, v in oracle["SC-01"].items() if k != "detail_reads_for_direct"}
            and direct == oracle["SC-01"]["value"], "OTD oracle mismatch")
    stock = scenarios["SC-02"]
    collections = use.stock_sets(data, stock)
    actual = use.stock_result(collections, stock["need"])
    fanout = len(collections["inbound"]) * actual["current"] + len(collections["on_hand"]) * actual["inbound"]
    require({**actual, "invalid_join": fanout} == oracle["SC-02"], "stock oracle mismatch")
    facts, converted = use.alternative_facts(data, scenarios["SC-03"], stock)
    require(use.evaluate_alternative(facts) == oracle["SC-03"]["base"] and
            converted == oracle["SC-03"]["converted_stock"], "CR-03 oracle mismatch")
    leaves = use.leaf_demand(data, scenarios["SC-04"])
    # SC-04 alone allows empty inbound on the complete, validated fixture.
    gaps = {item: use.stock_result(use.stock_sets(data, {**stock, "item": item}), quantity,
                                   complete_empty_as_zero=True)["short"]
            for item, quantity in leaves.items()}
    require(leaves == oracle["SC-04"]["leaves"] and gaps == oracle["SC-04"]["short"], "BOM oracle mismatch")
    require(use.capacity(data, scenarios["SC-07"]) == oracle["SC-07"], "capacity oracle mismatch")
    return {name: {"keys": sorted(values), "count": len(values),
                   "key_value_sha256": sha256("\n".join(f"{k}={v:.4f}" for k, v in sorted(values.items())).encode()).hexdigest()}
            for name, values in collections.items()}
