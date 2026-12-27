"""P2 mapping inputs. Actual C1 revisions and graph selection digests come from the workbench."""
from cognitive_platform.domains.a_assets.a5_model import GraphDetail, GraphEndpoint, GraphField
from cognitive_platform.domains.c_resources.c1_inputs import GraphManifest

from ..business_data.schema import TABLES
from ..business_data.extension import BINDINGS, SCHEMA
from ..graph_data.projection import INSTANCE_NS, LABELS, RELATIONS
from ..ontology.v1_2 import SC
from .catalog import catalog


# Bind the business role, even when the source simply calls the column 'status' or 'unit'.
RELATIONAL_FIELDS = {
    "customer_orders": {"customer_id": "order_customer_key", "item_id": "order_item_key", "created_at": "created_at"},
    "atp_commitments": {"committed_qty": "commitment_quantity", "quantity_unit": "commitment_unit",
                        "order_id": "atp_order_key", "created_at": "commitment_created_at"},
    "metric_results": {"result_id": "result_id", "plant_id": "result_plant_key", "unit": "result_unit",
                       "customer_grade": "result_customer_grade", "observed_at": "result_observed_at"},
    "inventory": {"item_id": "inventory_item_key", "reservation_scope": "reservation_scope",
                  "unit": "inventory_unit", "last_updated": "last_updated"},
    "inventory_inbound": {
        "source_type": "inbound_source_type",
        "inbound_id": "inbound_key", "item_id": "inbound_item_key", "source_id": "po_id",
        "plant_id": "inbound_plant_key", "storage_location": "inbound_location_key",
        "status": "inbound_status", "unit": "inbound_unit", "observed_at": "inbound_observed_at",
    },
    "purchase_orders": {
        "po_id": "purchase_key", "supplier_id": "purchase_supplier_key", "item_id": "purchase_item_key",
        "plant_id": "purchase_plant_key", "ordered_quantity": "purchase_ordered",
        "received_quantity": "purchase_received", "expected_arrival_date": "purchase_eta",
        "unit": "purchase_unit", "status": "purchase_status", "observed_at": "purchase_observed_at",
        "storage_location": "purchase_location_key",
    },
    "production_orders": {
        "order_id": "wo_order_key", "item_id": "wo_item_key", "plant_id": "wo_plant_key",
        "quantity": "planned_quantity", "status": "production_order_status", "unit": "wo_unit",
        "bom_id": "wo_bom_key", "routing_id": "wo_routing_key",
        "planned_start": "planned_start", "planned_end": "planned_end",
    },
    "operations": {
        "prod_order_id": "operation_wo_key", "wc_id": "operation_center_key",
        "routing_operation_id": "operation_template_key", "planned_hours": "operation_plan_hours",
        "actual_hours": "operation_actual_hours",
    },
    "work_center_calendar": {
        "calendar_id": "calendar_key", "wc_id": "calendar_center_key", "work_date": "work_date",
        "available_hours": "base_hours", "maintenance_hours": "maintenance_hours", "overtime_hours": "overtime_hours",
    },
    "work_center_shifts": {"shift_id": "shift_key", "wc_id": "shift_center_key", "shift_name": "shift_name",
                           "start_time": "start_time", "end_time": "end_time"},
    "work_center_maintenance_schedule": {
        "maintenance_id": "maintenance_key", "wc_id": "maintenance_center_key", "status": "maintenance_status",
        "start_datetime": "maintenance_start", "end_datetime": "maintenance_end",
    },
}

PERIOD = {"valid_from": "valid_from", "valid_to": "valid_to_exclusive"}
GRAPH_FIELDS = {
    "plants": {"plant_id": "plant_id_key", "plant_name": "plant_name"},
    "items": {"procurement_mode": "procurement_mode"},
    "bom_headers": {"bom_id": "header_key", "bom_version": "header_version", "status": "header_status",
                    "item_id": "header_item_key", "plant_id": "header_plant_key"},
    "bom_items": {"bom_line_id": "bom_line_key", "scrap_rate": "scrap_factor", "unit": "line_unit"},
    "bom_alternatives": {"alternative_id": "alternative_key", "bom_line_id": "alternative_line_key",
                         "unit": "alternative_unit"},
    "customer_contracts": {**PERIOD, "contract_version_id": "contract_version_key", "contract_id": "contract_number",
                           "version": "contract_version", "status": "contract_status",
                           "allows_substitution": "substitution_permission"},
    "item_suppliers": {**PERIOD, "qualification_id": "qualification_key", "status": "qualification_status"},
    "quality_certifications": {**PERIOD, "cert_id": "certificate_key", "status": "certification_status",
                               "purpose": "certification_purpose"},
}


def scalar(column):
    return {"VARCHAR": "string", "DECIMAL": "decimal", "INT": "integer", "TINYINT": "integer",
            "DATE": "date", "TIME": "time", "DATETIME": "dateTime", "JSON": "unsupported"}[
                column.sql_type.split("(")[0]]


def foundation_catalog(manifest, *, extended=False):
    schema = SCHEMA if extended else TABLES
    groups = catalog(manifest, schema=schema)
    if extended:
        for group, names in (
            ("stock-and-purchasing", ("finished_items", "component_items", "purchase_eta_history")),
            ("production-and-capacity", ("wo_bom_freeze", "operation_dependencies")),
        ):
            for table in names:
                owner, _ = BINDINGS[table]
                key = schema[table].key
                groups[group]["tables"][table] = dict(iri=str(SC[owner]), key=key, fields=[],
                    template=INSTANCE_NS + owner + "/{" + key + "}")
        for group, source, target, predicate, column in (
            ("stock-and-purchasing", "purchase_eta_history", "purchase_orders", "eta_purchase", "po_id"),
            ("production-and-capacity", "wo_bom_freeze", "production_orders", "freeze_order", "prod_order_id"),
        ):
            groups[group]["joins"].append(dict(subject=source, object=target, via=source, iri=str(SC[predicate]),
                                               subject_column=schema[source].key, object_column=column))
    for group in groups.values():
        if group["kind"] == "PROPERTY_GRAPH":
            group["annotation"] = "按单条关系生成候选。实际清单、授权、批次和修订由 C1 复核。"
            for name, spec in group["tables"].items():
                for field in spec["properties"]:
                    prop = GRAPH_FIELDS.get(name, {}).get(field["column"])
                    if extended and name in BINDINGS:
                        prop = BINDINGS[name][1].get(field["column"], prop)
                    if prop:
                        field["iri"] = str(SC[prop])
            continue
        for name, spec in group["tables"].items():
            fields = {field["column"]: field for field in spec["fields"]}
            for column in schema[name].columns:
                prop = RELATIONAL_FIELDS.get(name, {}).get(column.name)
                if extended and name in BINDINGS:
                    prop = BINDINGS[name][1].get(column.name, prop)
                if prop:
                    fields[column.name] = dict(column=column.name, iri=str(SC[prop]), datatype=scalar(column))
            spec["fields"] = list(fields.values())
    return groups


def graph_inventory(graph, resource, *, tables=TABLES):
    """Proposed C1 shape for review. Only the trusted provider can attest a loaded batch."""
    labels = {node["iri"]: node["labels"][0] for node in graph["nodes"]}
    edges = {(labels[edge["start"]], edge["type"], labels[edge["end"]]) for edge in graph["relationships"]}
    return GraphManifest(
        source_id=resource.source_id, source_revision=resource.source_revision,
        resource_id=resource.resource_id, resource_revision=resource.revision, load_batch_id=graph["batch"],
        nodes=[dict(label=label, keys=[tables[name].key],
                    properties=[c.name for c in tables[name].columns if c.name != tables[name].key])
               for name, label in LABELS.items()],
        edges=[dict(start=start, relationship=predicate, end=end, properties=[])
               for start, predicate, end in sorted(edges)],
    )


def graph_details(groups, manifest, *, schema=TABLES):
    """One oriented edge per A5 form. Keys identify endpoints and must not be repeated as properties."""
    tables = {table: spec for group in groups.values() if group["kind"] == "PROPERTY_GRAPH"
              for table, spec in group["tables"].items()}
    for source, _, target, predicate, forward in RELATIONS:
        start, end = (source, target) if forward else (target, source)
        endpoints, fields = {}, []
        for owner, table in (("START", start), ("END", end)):
            spec = tables[table]
            endpoints[owner] = GraphEndpoint(iri=spec["iri"], label=LABELS[table], keys=(spec["key"],))
            columns = {c.name: c for c in schema[table].columns}
            for field in spec["properties"]:
                if field["iri"] and field["column"] != spec["key"]:
                    fields.append(GraphField(owner=owner, name=field["property"], iri=field["iri"],
                                             datatype=scalar(columns[field["column"]])))
        yield GraphDetail(manifest_digest=manifest["digest"], load_batch_id=manifest["load_batch_id"],
                          start=endpoints["START"], end=endpoints["END"], predicate=str(SC[predicate]),
                          relationship=predicate, direction="OUT", fields=tuple(fields))
