"""Review candidates for A5. Physical A5 resources must be resolved by C1."""

from ..graph_data.projection import INSTANCE_NS, LABELS, RELATIONS
from ..ontology.v1_2 import SC

# class, physical key and typed fields, grouped by runtime use
RELATIONAL = {
    "fulfilment": {
        "customer_orders": ("CustomerOrder", "order_id", (
            ("order_id", "order_id", "string"), ("customer_grade", "order_customer_grade", "string"),
            ("customer_id", "fact_reference_key", "string"), ("item_id", "fact_item_key", "string"),
            ("plant_id", "order_plant_key", "string"), ("quantity", "quantity", "decimal"),
            ("unit", "unit", "string"), ("requested_date", "requested_date", "date"),
            ("status", "order_status", "string"))),
        "atp_commitments": ("ATPCommitment", "commitment_id", (
            ("commitment_id", "commitment_id", "string"), ("commitment_version", "commitment_version", "integer"),
            ("committed_date", "commitment_committed_date", "date"),
            ("actual_delivery_date", "actual_delivery_date", "date"),
            ("committed_qty", "planned_amount", "decimal"), ("quantity_unit", "fact_unit", "string"))),
        "metric_results": ("OTDResult", "result_id", (
            ("value", "metric_value", "decimal"), ("metric_revision", "result_metric_revision", "string"),
            ("eligible_count", "result_eligible_count", "integer"),
            ("qualified_count", "result_qualified_count", "integer"),
            ("observation_batch", "result_observation_batch", "string"),
            ("contributor_scope", "result_contributor_scope", "string"),
            ("time_role", "result_time_role", "string"), ("grain", "result_grain", "string"),
            ("period_start", "period_start", "date"), ("period_end", "period_end", "date"),
            ("customer_grade", "customer_grade", "string"), ("plant_id", "plant_key", "string"),
            ("unit", "fact_unit", "string"), ("observed_at", "observed_at", "dateTime"))),
    },
    "stock-and-purchasing": {
        "inventory": ("Inventory", "inventory_id", (
            ("inventory_id", "inventory_id", "string"), ("item_id", "fact_item_key", "string"),
            ("plant_id", "inventory_plant_id", "string"), ("storage_location", "storage_location", "string"),
            ("on_hand_qty", "inventory_on_hand", "decimal"), ("reserved_qty", "inventory_reserved", "decimal"),
            ("reservation_scope", "fact_scope", "string"), ("unit", "fact_unit", "string"),
            ("last_updated", "observed_at", "dateTime"))),
        "inventory_inbound": ("InTransitItem", "inbound_id", (
            ("inbound_id", "record_key", "string"), ("item_id", "fact_item_key", "string"),
            ("source_id", "fact_reference_key", "string"), ("plant_id", "plant_key", "string"),
            ("storage_location", "fact_location_key", "string"), ("quantity", "in_transit_detail_quantity", "decimal"),
            ("expected_arrival_date", "expected_arrival", "date"), ("status", "fact_status", "string"),
            ("unit", "fact_unit", "string"), ("observed_at", "observed_at", "dateTime"))),
        "purchase_orders": ("PurchaseOrder", "po_id", (
            ("po_id", "record_key", "string"), ("supplier_id", "fact_reference_key", "string"),
            ("item_id", "fact_item_key", "string"), ("plant_id", "plant_key", "string"),
            ("ordered_quantity", "planned_amount", "decimal"), ("received_quantity", "actual_amount", "decimal"),
            ("expected_arrival_date", "due_date", "date"), ("unit", "fact_unit", "string"),
            ("status", "fact_status", "string"), ("observed_at", "observed_at", "dateTime"))),
    },
    "production-and-capacity": {
        "production_orders": ("ProductionOrder", "prod_order_id", (
            ("prod_order_id", "wo_id", "string"), ("order_id", "fact_reference_key", "string"),
            ("item_id", "fact_item_key", "string"), ("plant_id", "plant_key", "string"),
            ("quantity", "planned_amount", "decimal"), ("status", "fact_status", "string"))),
        "operations": ("Operation", "operation_id", (
            ("operation_id", "op_id", "string"), ("prod_order_id", "fact_reference_key", "string"),
            ("wc_id", "fact_center_key", "string"), ("planned_hours", "planned_amount", "decimal"),
            ("actual_hours", "actual_amount", "decimal"), ("status", "operation_status", "string"))),
        "work_center_calendar": ("CapacityModel", "calendar_id", (
            ("wc_id", "fact_center_key", "string"), ("work_date", "due_date", "date"),
            ("available_hours", "planned_amount", "decimal"), ("maintenance_hours", "actual_amount", "decimal"))),
        "work_center_shifts": ("ShiftDef", "shift_id", (
            ("shift_id", "record_key", "string"), ("wc_id", "fact_center_key", "string"))),
        "work_center_maintenance_schedule": ("MaintenancePlan", "maintenance_id", (
            ("maintenance_id", "record_key", "string"), ("wc_id", "fact_center_key", "string"),
            ("status", "fact_status", "string"))),
    },
}
JOINS = {
    "fulfilment": (
        ("atp_commitments", "atp_commitment_order_ref", "customer_orders", "atp_commitments", "commitment_id", "order_id"),
        ("customer_orders", "generates", "atp_commitments", "atp_commitments", "order_id", "commitment_id"),
    ),
    "stock-and-purchasing": (
        ("inventory_inbound", "purchase_reference", "purchase_orders", "inventory_inbound", "inbound_id", "source_id"),
    ),
    "production-and-capacity": (
        ("operations", "operation_wo_ref", "production_orders", "operations", "operation_id", "prod_order_id"),
    ),
}
GRAPH_GROUPS = {
    "core-graph": ("plants", "storage_locations", "items", "customers", "suppliers", "work_centers",
                   "routings", "routing_operations", "routing_alternatives", "routing_operation_dependencies",
                   "work_center_setup_matrix"),
    "product-structure": ("bom_headers", "bom_items", "bom_alternatives"),
    "constraints": ("customer_contracts", "item_suppliers", "quality_certifications"),
}
GRAPH_PROPERTIES = {
    "items": {"item_id": "item_id", "item_description": "item_description",
              "item_category": "item_category", "base_unit": "item_base_unit"},
    "customers": {"customer_id": "customer_id", "customer_name": "customer_name",
                  "priority_level": "priority_level"},
    "suppliers": {"supplier_id": "supplier_id", "supplier_name": "supplier_name"},
    "bom_headers": {"bom_id": "record_key", "effective_from": "valid_from", "effective_to": "valid_to_exclusive"},
    "bom_items": {"bom_line_id": "record_key", "quantity_per": "quantity_per", "unit": "fact_unit"},
    "bom_alternatives": {"substitution_ratio": "substitution_ratio", "status": "approval_status", "unit": "fact_unit",
                         "effective_from": "valid_from", "effective_to": "valid_to_exclusive"},
    "work_centers": {"wc_id": "wc_id", "plant_id": "plant_id"},
    "routings": {"routing_id": "routing_id", "routing_version": "routing_version",
                 "effective_from": "valid_from", "effective_to": "valid_to_exclusive"},
}
PURPOSE = {"fulfilment": "承诺及履约指标", "stock-and-purchasing": "库存、采购及共同观察事实",
           "production-and-capacity": "工单、实际工序及产能事实", "core-graph": "核心实体和工艺结构",
           "product-structure": "工厂与版本化 BOM/替代", "constraints": "合同、供货资格、质量认证"}


def catalog(manifest, *, schema=None):
    from ..business_data.schema import TABLES

    definitions = TABLES if schema is None else schema

    mappings = {}
    for group, tables in RELATIONAL.items():
        mappings[group] = {
            "kind": "RELATIONAL", "schema": manifest["schemas"]["facts"], "state": "CANDIDATE",
            "purpose": PURPOSE[group], "source": "C1 platform facts", "approval": "PENDING", "runtime": "NOT_RUN",
            "model_version": manifest["ontology"]["version"],
            "tables": {table: {"iri": str(SC[cls]), "key": key, "template": INSTANCE_NS + cls + "/{" + key + "}",
                               "fields": [{"column": column, "iri": str(SC[prop]), "datatype": dtype}
                                          for column, prop, dtype in fields]}
                       for table, (cls, key, fields) in tables.items()},
            "joins": [{"subject": subject, "iri": str(SC[prop]), "object": target, "via": via,
                       "subject_column": left, "object_column": right}
                      for subject, prop, target, via, left, right in JOINS[group]],
        }
    for group, tables in GRAPH_GROUPS.items():
        mappings[group] = {
            "kind": "PROPERTY_GRAPH", "state": "CANDIDATE", "authority": "C1_GRAPH_via_A5",
            "purpose": PURPOSE[group], "approval": "PENDING", "runtime": "NOT_RUN",
            "model_version": manifest["ontology"]["version"],
            "tables": {table: {"iri": str(SC[LABELS[table]]), "key": TABLES[table].key,
                               "label": LABELS[table], "scope_label": "T04SupplyChain",
                               "properties": [{"column": column.name, "candidate_type": column.sql_type,
                                               "property": column.name,
                                               "iri": str(SC[GRAPH_PROPERTIES[table][column.name]])
                                               if column.name in GRAPH_PROPERTIES.get(table, {}) else None,
                                               "graph_storage": ("decimal-string" if column.sql_type.startswith("DECIMAL")
                                                                 else "iso-date-string" if column.sql_type == "DATE"
                                                                 else "native")}
                                              for column in definitions[table].columns]}
                       for table in tables},
            "relationships": [{"source": table, "field": column, "target": target, "type": predicate,
                               "iri": str(SC[predicate]), "forward": forwards}
                              for table, column, target, predicate, forwards in RELATIONS if table in tables],
            "compatibility": "UNVERIFIED",
            "annotation": "现行 A5 图 Candidate 支持图清单摘要；显式关系执行配置待 C1 契约批准。",
        }
    return mappings


def candidate(name, spec, anchor, resources, graph_import=None):
    """Use resolved A5 Resource values (C1 ids and revisions) from the approved caller."""
    from cognitive_platform.domains.a_assets.a5_model import Candidate, ClassItem, DataItem, ObjectItem

    if spec["kind"] == "PROPERTY_GRAPH" and graph_import is None:
        raise ValueError("The reviewed graph manifest reference is required")
    items = []
    if spec["kind"] == "RELATIONAL":
        if set(resources) != set(spec["tables"]):
            raise ValueError("An exact set of approved C1 structural resources is required")
        for table, details in spec["tables"].items():
            items.append(ClassItem(item_id=table, iri=details["iri"], resource_id=resources[table].resource_id,
                                   keys=(details["key"],), template=details["template"]))
            for field in details["fields"]:
                items.append(DataItem(item_id=table + "." + field["column"], subject=table, iri=field["iri"],
                                      column=field["column"], datatype=field["datatype"]))
        for join in spec["joins"]:
            subject, target = join["subject"], join["object"]
            items.append(ObjectItem(item_id=subject + ".join", iri=join["iri"], subject=subject, object=target,
                                    via=resources[join["via"]].resource_id, subject_columns=(join["subject_column"],),
                                    object_columns=(join["object_column"],)))
    return Candidate(name=name, kind=spec["kind"], b1=anchor, resources=tuple(resources.values()),
                     items=tuple(items), graph_import=graph_import)
