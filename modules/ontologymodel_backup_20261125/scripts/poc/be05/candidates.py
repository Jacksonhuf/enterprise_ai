"""Input recipes for creating A5 candidates, not runtime Mapping files."""

from cognitive_platform.domains.a_assets.a5_model import Association, Candidate, ClassItem, DataItem, ObjectItem

from .derive import GROUPS, PocError


SC = "urn:enterprise-cognitive-platform:supply-chain#"


def candidate(group, anchor, resources):
    database, tables = GROUPS[group]
    if set(resources) != tables:
        raise PocError("INCOMPLETE_C1_REFERENCES")
    items = []

    def relation(table):
        return resources[table].resource_id

    def entity(name, term, table, key):
        items.append(ClassItem(item_id=name, iri=SC + term, resource_id=relation(table), keys=(key,),
                               template=f"urn:ecp:be05:{database}/{name}/{{{key}}}"))

    def properties(subject, datatype, *fields):
        for field in fields:
            column, term = field if isinstance(field, tuple) else (field, field)
            items.append(DataItem(item_id=f"{subject}.{term}", iri=SC + term, subject=subject, column=column,
                                  datatype=datatype, conversion="INT01_BOOLEAN" if datatype == "boolean" else "IDENTITY"))

    def link(term, subject, target, table, left, right):
        items.append(ObjectItem(item_id=term, iri=SC + term, subject=subject, object=target, via=relation(table),
                                subject_columns=(left,), object_columns=(right,)))

    if group == "A":
        entity("customer-order", "CustomerOrder", "customer_orders", "order_id")
        entity("production-order", "ProductionOrder", "production_orders", "wo_id")
        entity("operation", "Operation", "operations", "op_id")
        entity("operation-time", "TimeModel", "operations", "op_id")
        entity("dependency", "OperationDependency", "operation_dependencies", "id")
        properties("customer-order", "string", "order_id", ("status", "order_status"))
        properties("customer-order", "date", "requested_date", "committed_date")
        properties("customer-order", "decimal", "quantity")
        properties("production-order", "string", "wo_id", ("status", "production_order_status"))
        properties("production-order", "decimal", "planned_quantity", "scrap_quantity")
        properties("production-order", "dateTime", "planned_start", "planned_end")
        properties("operation", "string", "op_id", "op_description", ("status", "operation_status"))
        properties("operation", "integer", "op_sequence")
        properties("operation", "boolean", "parallel_flag", "quality_hold_flag")
        properties("operation-time", "decimal", ("setup_time_hours", "setup_time"), ("queue_time_hours", "queue_time"),
                   ("move_time_hours", "move_time"), ("total_lead_time_hours", "total_lead_time"))
        properties("dependency", "string", ("id", "dependency_id"))
        link("triggers", "customer-order", "production-order", "production_orders", "order_id", "wo_id")
        link("contains", "production-order", "operation", "operations", "wo_id", "op_id")
        link("time_model", "operation", "operation-time", "operations", "op_id", "op_id")
        link("dependency_predecessor", "dependency", "operation", "operation_dependencies", "id", "predecessor_op_id")
        link("dependency_successor", "dependency", "operation", "operation_dependencies", "id", "op_id")
        link("precedes", "operation", "operation", "operation_dependencies", "predecessor_op_id", "op_id")
    else:
        entity("inventory", "Inventory", "inventory", "inventory_id")
        entity("inventory-quantity", "QuantityModel", "inventory", "inventory_id")
        entity("commitment", "ATPCommitment", "atp_commitments", "commitment_id")
        entity("inbound", "InTransitItem", "inventory_inbound", "inbound_id")
        entity("shift", "ShiftDef", "work_center_shifts", "shift_id")
        entity("maintenance", "MaintenancePlan", "work_center_maintenance_schedule", "maintenance_id")
        properties("inventory", "string", "inventory_id", ("plant_id", "inventory_plant_id"), "storage_location", "data_source")
        properties("inventory", "decimal", "reorder_point")
        properties("inventory", "dateTime", "last_updated")
        properties("inventory-quantity", "decimal", "on_hand_qty", "in_transit_qty", "reserved_qty", "available_qty")
        properties("commitment", "string", "commitment_id", "commitment_type", "risk_level", "created_by")
        properties("commitment", "integer", "commitment_version", "deviation_days")
        properties("commitment", "decimal", "confidence_score", "cost_impact")
        properties("commitment", "date", ("committed_date", "commitment_committed_date"), "actual_delivery_date")
        properties("commitment", "dateTime", ("created_at", "commitment_created_at"))
        items.append(DataItem(item_id="inbound.po_id", iri=SC + "po_id", subject="inbound", column="source_id",
                              datatype="string", equals=("source_type", "PO")))
        properties("inbound", "date", ("expected_arrival_date", "expected_arrival"))
        properties("inbound", "decimal", ("quantity", "in_transit_detail_quantity"))
        properties("shift", "string", "shift_name")
        link("quantity_model", "inventory", "inventory-quantity", "inventory", "inventory_id", "inventory_id")
    return Candidate(
        name=f"BE-05 group {group}", kind="RELATIONAL", b1=anchor, items=tuple(items),
        resources=tuple(resources[name] for name in sorted(tables)),
        associations=tuple(Association(kind="DEPENDENCY" if table in ("purchase_orders", "work_center_calendar") else "SOURCE",
                                       resource_id=relation(table)) for table in sorted(tables)),
        source_note="Repository seed/BE-04 schema; physical metadata must be confirmed before runtime",
    )
