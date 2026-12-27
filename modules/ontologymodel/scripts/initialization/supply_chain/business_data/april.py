"""Read the checked-in April example as data. No SQL execution or connection."""
import csv
from decimal import Decimal
import re

from ..initialize import MODULE, digest
from ..validation.checks import require
from .extension import EXTRA, SCHEMA

SOURCE = MODULE / "scripts/data_setup/mysql/create-database.sql"
SOURCE_HASH = "394a6b355e6dbe6e25cbb17e4863259f7beff598b5d041cbe695d8403eacd1d0"
PLANT = "PLANT1"
AS_OF = "2026-04-02 08:00:00"


def source_rows():
    text = SOURCE.read_text(encoding="utf8")
    require(digest(text.encode()) == SOURCE_HASH, "April fixture changed. Review before rebuilding.")
    blocks = re.findall(r"INSERT INTO (\w+)\s*\(([^)]+)\)\s*VALUES\s*(.*?);", text, re.S)
    result = {}
    for name, columns, values in blocks:
        if name not in SCHEMA:
            continue
        names = [key.strip() for key in columns.split(",")]
        result[name] = []
        for line in values.splitlines():
            value = line.strip().rstrip(",")
            require(value.startswith("(") and value.endswith(")"), f"Unknown literal format: {name}")
            fields = next(csv.reader([value[1:-1]], quotechar="'", skipinitialspace=True))
            result[name].append(dict(zip(names, (None if v == "NULL" else v for v in fields), strict=True)))
    return result


def extend(data):
    """Append April demo inputs, including simulated purchasing links, never approvals."""
    raw = source_rows()
    keys = {}
    for name in EXTRA:
        for row in data[name]:
            for c in SCHEMA[name].columns:
                row.setdefault(c.name, None)

    def add(name, source=None, **changes):
        values = {**(source or {}), **changes}
        record = {}
        for c in SCHEMA[name].columns:
            value = values.get(c.name)
            require(value is not None or c.nullable, f"Missing {name}.{c.name}")
            if value is not None and c.sql_type in ("INT", "TINYINT(1)"):
                value = int(value)
            record[c.name] = value
        data[name].append(record)
        keys.setdefault(name, []).append(record[SCHEMA[name].key])

    add("plants", plant_id=PLANT, plant_name="1 号厂")
    for code, title in (("FG", "成品库"), ("RM", "物料库")):
        add("storage_locations", storage_location=code, plant_id=PLANT, location_name=title)
    for name in ("customers", "suppliers", "work_centers", "work_center_calendar", "finished_items"):
        for row in raw[name]:
            add(name, row)
    components = dict(COMP_CHIP_X1="芯片", COMP_BOARD_A="主板", COMP_CASE_A="结构件",
                      COMP_TESTKIT="测试套件", COMP_CHIP_X1_ALT="替代芯片", COMP_PANEL_C="面板")
    require(set(components) == {row["item_id"] for row in raw["component_items"]}, "Component scope drift")
    for item, label in components.items():
        add("component_items", item_id=item, item_description=label, unit="EA")
        add("items", item_id=item, item_description=label, item_category="COMPONENT",
            base_unit="EA", is_finished=0, is_component=1, procurement_mode="BUY")
    for row in raw["finished_items"]:
        add("items", row, base_unit="EA", is_finished=1, is_component=0, procurement_mode="MAKE")
    customers = {r["customer_id"]: r for r in raw["customers"]}
    orders = {r["order_id"]: r for r in raw["customer_orders"]}
    for row in orders.values():
        add("customer_orders", row, plant_id=PLANT, unit="EA", customer_grade=customers[row["customer_id"]]["priority_level"])
    for row in raw["atp_commitments"]:
        add("atp_commitments", row, committed_qty=orders[row["order_id"]]["quantity"], quantity_unit="EA")
    for row in raw["inventory"]:
        net = Decimal(row["on_hand_qty"]) - Decimal(row["reserved_qty"])
        add("inventory", row, reported_available=row["available_qty"], available_qty=str(max(net, 0)),
            uncovered_reserved_qty=str(max(-net, 0)), reservation_scope="SOURCE_HORIZON", unit="EA")
    purchases = {r["po_id"]: r for r in raw["purchase_orders"]}
    suppliers = {r["item_id"]: r["supplier_id"] for r in raw["item_suppliers"]}
    require(len(suppliers) == len(raw["item_suppliers"]), "Ambiguous April supply link")
    require(set(purchases) == {r["source_id"] for r in raw["inventory_inbound"]}, "April purchase scope")
    for row in raw["inventory_inbound"]:
        origin = dict(plant_id=PLANT, storage_location="RM", unit="EA", observed_at=AS_OF, status=row["status"].upper())
        po = purchases[row["source_id"]]
        require(all(po[k] == row[k] for k in ("status", "item_id", "expected_arrival_date")), "PO mismatch")
        # Both orders are outstanding in full at this snapshot. No delivery or approval is inferred.
        add("purchase_orders", po, **origin, supplier_id=suppliers[row["item_id"]], received_quantity=0)
        add("inventory_inbound", row, **origin)
    # Bounded demonstration interval for master records without an explicit end.
    period = dict(plant_id=PLANT, effective_from="2026-01-01", effective_to="2027-01-01")
    for row in raw["item_suppliers"]:
        add("item_suppliers", row, qualification_id=row["id"], plant_id=PLANT,
            valid_from=period["effective_from"], valid_to=period["effective_to"], status="LISTED")
    headers = {row["parent_item_id"]: row["bom_id"] for row in raw["bom_headers"]}
    for row in raw["bom_headers"]:
        add("bom_headers", row, item_id=row["parent_item_id"], status="RELEASED", **period)
    for n, row in enumerate(raw["bom_items"], 1):
        add("bom_items", row, bom_line_id=row["bom_item_id"], component_item_id=row["child_item_id"],
            unit="EA", line_no=n, scrap_rate=str(Decimal(row["scrap_factor"]) - 1))
    for row in raw["bom_alternatives"]:
        add("bom_alternatives", row, alternative_id=row["alt_id"], bom_line_id=row["bom_item_id"],
            alternate_item_id=row["alt_item_id"], unit="EA", status=row["approval_status"].upper(), **period)
    for row in raw["routings"]:
        add("routings", row, status="REFERENCE", **period)
    for row in raw["routing_alternatives"]:
        add("routing_alternatives", row, routing_alternative_id=row["id"], status="CONDITIONAL")
    routes = {r["item_id"]: r["routing_id"] for r in raw["routings"] if r["routing_type"] == "Standard"}
    steps = {}
    for row in raw["routing_operations"]:
        key = row["routing_id"], row["op_sequence"]
        steps[key] = row
        add("routing_operations", row, routing_operation_id=row["routing_op_id"],
            operation_sequence=row["op_sequence"], operation_name=row["routing_op_id"])
    work = {r["wo_id"]: r for r in raw["production_orders"]}
    for row in work.values():
        item = row["item_id"]
        add("production_orders", row, prod_order_id=row["wo_id"], quantity=row["planned_quantity"], unit="EA",
            plant_id=PLANT, bom_id=headers[item], routing_id=routes[item])
    operations = {r["op_id"]: r for r in raw["operations"]}
    for row in operations.values():
        route = routes[work[row["wo_id"]]["item_id"]]
        step = steps[route, row["op_sequence"]]
        require(step["wc_id"] == row["wc_id"], "April resource mismatch")
        hours = Decimal(row["setup_time_hours"]) + Decimal(row["process_time_per_unit_hours"]) * Decimal(
            work[row["wo_id"]]["planned_quantity"])
        add("operations", row, operation_id=row["op_id"], prod_order_id=row["wo_id"],
            routing_operation_id=step["routing_op_id"], planned_hours=str(hours.quantize(Decimal("0.01"))))
    for row in raw["operation_dependencies"]:
        add("operation_dependencies", dependency_id=row["id"], prod_order_id=operations[row["op_id"]]["wo_id"],
            predecessor_id=row["predecessor_op_id"], successor_id=row["op_id"])
    return keys
