"""Offline business acceptance. Nothing here runs inside D, C1, C2 or the platform."""

from datetime import datetime, timedelta
from decimal import Decimal


def latest_commitments(data):
    selection = {}
    for item in data["atp_commitments"]:
        key = item["order_id"]
        ordering = (item["commitment_version"], item["commitment_id"])
        previous = selection.get(key)
        if previous is None or ordering > (previous["commitment_version"], previous["commitment_id"]):
            selection[key] = item
    return selection


def delivered_otd(data, request):
    selection = latest_commitments(data)
    ordered = (order for order in data["customer_orders"] if
               (order["plant_id"], order["customer_grade"]) == (request["plant"], request["grade"]))
    eligible = []
    for order in ordered:
        selected = selection.get(order["order_id"])
        if (selected is not None and selected["actual_delivery_date"] is not None
                and request["start"] <= selected["committed_date"] < request["end"]):
            eligible.append(selected)
    late = [item["order_id"] for item in eligible if item["actual_delivery_date"] > item["committed_date"]]
    ratio = None if not eligible else (
        Decimal(100) * (len(eligible) - len(late)) / len(eligible)
    ).quantize(Decimal("0.01"))
    return {"eligible": [item["order_id"] for item in eligible], "winning": [item["commitment_id"] for item in eligible],
            "late": late, "value": None if ratio is None else str(ratio), "denominator": len(eligible)}


def direct_otd(results, request, *, authorized_scope):
    """Validate a frozen result row from the fixture. Not a G authorization adapter."""
    row = next(row for row in results if row["result_id"] == request["direct"])
    scope = f"{request['plant']}/{request['grade']}/{request['start'][:7]}"
    if authorized_scope != scope:
        raise PermissionError("OFFLINE_DENIED")
    expected = (request["plant"], request["grade"], request["start"], request["end"], "PERCENT",
                "PLANT_CUSTOMER_GRADE_PERIOD", "COMMITTED_DATE", "otd-be11-v1-candidate", scope)
    fields = ("plant_id", "customer_grade", "period_start", "period_end", "unit", "grain", "time_role",
              "metric_revision", "contributor_scope")
    if tuple(row[field] for field in fields) != expected or row["eligible_count"] <= 0:
        raise ValueError("RESULT_NOT_FOR_SLICE")
    if (row["observed_at"][:10] < row["period_end"] or not row["observation_batch"]
            or not 0 <= row["qualified_count"] <= row["eligible_count"]
            or not 0 <= Decimal(row["value"]) <= 100):
        raise ValueError("INVALID_RESULT_PROVENANCE")
    return row["value"]


def stock_sets(data, request, *, immediate=False):
    observed = request["observation"].removesuffix("Z").replace("T", " ")
    scope = (request["item"], request["plant"])
    balance = [row for row in data["inventory"] if (row["item_id"], row["plant_id"]) == scope
               and row["last_updated"] == observed]
    inbound = [] if immediate else [
        row for row in data["inventory_inbound"] if (row["item_id"], row["plant_id"]) == scope
        and row["observed_at"] == observed and row["expected_arrival_date"] <= request["need_date"]
        and row["status"] in ("SHIPPED", "CONFIRMED")
    ]
    if any(row["unit"] != request["unit"] for row in balance + inbound):
        raise ValueError("INCOMPATIBLE_UNIT")
    if any(row["reservation_scope"] != "OTHER_DEMANDS" for row in balance):
        raise ValueError("UNRESOLVED_RESERVATION_SCOPE")
    if not balance:
        raise ValueError("UNPROVEN_STOCK_SCOPE")
    result = {}
    for name, items, key, field in (
        ("on_hand", balance, "inventory_id", "on_hand_qty"),
        ("reserved", balance, "inventory_id", "reserved_qty"),
        ("inbound", inbound, "inbound_id", "quantity"),
    ):
        ledger = {row[key]: Decimal(str(row[field])) for row in items}
        if len(ledger) != len(items):
            raise ValueError("DUPLICATE_COLLECTION_KEY")
        result[name] = ledger
    return result


def stock_result(sets, need, *, complete_empty_as_zero=False):
    if not sets["inbound"] and not complete_empty_as_zero:
        raise ValueError("UNPROVEN_EMPTY_INBOUND")
    totals = {name: sum(values.values(), Decimal(0)) for name, values in sets.items()}
    current = totals["on_hand"] - totals["reserved"]
    expected = current + totals["inbound"]
    return {**{name + "_keys": sorted(values) for name, values in sets.items()}, **totals,
            "current": current, "projected": expected,
            "short": max(Decimal(str(need)) - expected, 0)}


def evaluate_alternative(facts, *, applicable=True, policy="STRONG_KLEENE"):
    """Scenario truth table. Transport errors are exercised in the platform suites."""
    if policy not in ("STRONG_KLEENE", "REQUIRE_COMPLETE") or len(facts) != 4:
        raise ValueError("INVALID_POLICY_OR_FACT_SHAPE")
    if applicable is False:
        return "NOT_APPLICABLE"
    if applicable is None or policy == "REQUIRE_COMPLETE" and None in facts:
        return "UNKNOWN"
    if False in facts:
        return "UNSATISFIED"
    return "UNKNOWN" if None in facts else "SATISFIED"


def alternative_facts(data, scenario, stock_request):
    def active(row, start, end):
        return row[start] <= scenario["at"] < row[end]

    order = next(row for row in data["customer_orders"] if row["order_id"] == scenario["order"])
    matches = [row for row in data["bom_alternatives"] if row["alternative_id"] == scenario["alternative"]]
    if not matches:
        return (None, None, None, None), None
    if len(matches) != 1:
        raise ValueError("AMBIGUOUS_ALTERNATIVE")
    candidate = matches[0]
    lines = [row for row in data["bom_items"] if row["bom_line_id"] == scenario["line"]]
    if (len(lines) != 1 or stock_request["plant"] != scenario["plant"] or order["plant_id"] != scenario["plant"]
            or lines[0]["component_item_id"] != stock_request["item"] or lines[0]["unit"] != stock_request["unit"]):
        raise ValueError("INCONSISTENT_ALTERNATIVE_SCOPE")
    alternative = candidate["alternate_item_id"]
    approved = (
        candidate["bom_line_id"] == scenario["line"] and candidate["plant_id"] == scenario["plant"]
        and active(candidate, "effective_from", "effective_to") and candidate["status"] == "APPROVED"
    )
    # Immediate substitution uses net stock, independent of possible future deliveries.
    balances = stock_sets(data, {**stock_request, "item": alternative, "plant": scenario["plant"],
                                 "unit": candidate["unit"]}, immediate=True)
    net = sum(balances["on_hand"].values()) - sum(balances["reserved"].values())
    converted = net * Decimal(str(candidate["substitution_ratio"]))
    qualifications = {row["qualification_id"] for row in data["item_suppliers"]
                      if row["item_id"] == alternative and row["plant_id"] == scenario["plant"]
                      and active(row, "valid_from", "valid_to") and row["status"] == "APPROVED"}
    certificates = [row for row in data["quality_certifications"] if row["qualification_id"] in qualifications]
    certificate = (any(active(row, "valid_from", "valid_to") and row["status"] == "APPROVED"
                       and row["purpose"] == "SUBSTITUTION" for row in certificates) if certificates else None)
    contracts = [row for row in data["customer_contracts"] if row["customer_id"] == order["customer_id"]
                 and row["item_id"] == order["item_id"] and row["plant_id"] == scenario["plant"]
                 and row["status"] == "EFFECTIVE" and active(row, "valid_from", "valid_to")]
    permitted = bool(contracts[0]["allows_substitution"]) if len(contracts) == 1 else None
    return (approved, converted >= scenario["need"], certificate, permitted), converted


def daily_etas(history, purchase):
    """Require three consecutive daily observations ending at the selected PO snapshot."""
    keys = ("po_id", "item_id", "plant_id", "supplier_id", "unit", "storage_location")
    if any(any(row[key] != purchase[key] for key in keys) for row in history):
        raise ValueError("DIFFERENT_PURCHASE_SCOPE")
    end = datetime.fromisoformat(purchase["observed_at"])
    times = [datetime.fromisoformat(row["observed_at"]) for row in history]
    if len(times) != len(set(times)) or any(t > end for t in times):
        raise ValueError("INVALID_OBSERVATION")
    series = dict(zip(times, (row["expected_arrival_date"] for row in history), strict=True))
    if end in series and series[end] != purchase["expected_arrival_date"]:
        raise ValueError("INCONSISTENT_CURRENT_ETA")
    dates = [end - timedelta(days=n) for n in (2, 1, 0)]
    if not all(day in series for day in dates):
        return None
    return tuple(series[day] for day in dates)


def bom_versions(data, item, plant, at, *, frozen=None, path=()):
    return sorted(row["bom_id"] for row in data["bom_headers"] if row["item_id"] == item and row["plant_id"] == plant
                  and (row["bom_id"] == frozen.get(path) if frozen is not None else
                       row["status"] == "RELEASED" and row["effective_from"] <= at < row["effective_to"]))


def bom_version(data, item, plant, at, *, frozen=None, path=()):
    versions = bom_versions(data, item, plant, at, frozen=frozen, path=path)
    if len(versions) != 1:
        raise ValueError("MISSING_OR_AMBIGUOUS_BOM")
    return versions[0]


def leaf_demand(data, request, *, budget=100, frozen=None, contributions=None):
    at, plant, unit = request["at"], request["plant"], request["unit"]
    items = {row["item_id"]: row for row in data["items"]}
    selected, paths = set(), []
    per_item = {}
    traversed = 0

    def expand(item, amount, visited, path):
        nonlocal traversed
        traversed += 1
        if traversed > budget or item in visited:
            raise ValueError("BOM_CYCLE_OR_BUDGET")
        if item not in items or items[item]["base_unit"] != unit:
            raise ValueError("INVALID_ITEM_OR_UNIT")
        if items[item]["procurement_mode"] == "BUY":
            per_item[item] = per_item.get(item, Decimal(0)) + amount
            paths.append((item, path, amount))
            return
        if items[item]["procurement_mode"] != "MAKE":
            raise ValueError("UNKNOWN_PROCUREMENT_MODE")
        selected.add(path)
        version = bom_version(data, item, plant, at, frozen=frozen, path=path)
        children = [row for row in data["bom_items"] if row["bom_id"] == version]
        if not children or any(row["unit"] != unit for row in children):
            raise ValueError("EMPTY_OR_INCOMPATIBLE_BOM")
        for line in children:
            factor = Decimal(str(line["quantity_per"])) * (1 + Decimal(str(line["scrap_rate"])))
            expand(line["component_item_id"], amount * factor, {*visited, item}, path + (line["bom_line_id"],))

    expand(request["item"], Decimal(str(request["quantity"])), set(), ())
    if frozen is not None and selected != frozen.keys():
        raise ValueError("EXTRANEOUS_FROZEN_PATH")
    if len({path for _, path, _ in paths}) != len(paths):
        raise ValueError("DUPLICATE_BOM_PATH")
    if contributions is not None:
        contributions.extend(paths)
    return per_item


def april_balance(data, request, *, protect_safety):
    """Independent arithmetic control. No substitution, promise, scheduling or allocation."""
    from ..business_data.april import AS_OF, PLANT

    if not isinstance(request.get("order"), str) or not request["order"].strip():
        raise ValueError("ORDER_REQUIRED")
    orders = [row for row in data["customer_orders"] if row["order_id"] == request["order"]
              and row["plant_id"] == PLANT and row["created_at"] <= AS_OF]
    if len(orders) != 1:
        raise ValueError("UNKNOWN_ORDER")
    order = orders[0]
    target = Decimal(order["quantity"])
    if "change" in request or "quantity" in request:
        change = request.get("change")
        if change not in ("SET", "ADD") or type(request.get("quantity")) is not int or request["quantity"] <= 0:
            raise ValueError("INVALID_CHANGE")
        target = request["quantity"] + (target if change == "ADD" else Decimal(0))

    def stock(item):
        records = [r for r in data["inventory"] if r["plant_id"] == PLANT and r["item_id"] == item
                   and r["last_updated"] == AS_OF and r["reservation_scope"] == "SOURCE_HORIZON"]
        if len(records) != 1 or records[0]["unit"] != order["unit"]:
            raise ValueError("INCOMPLETE_APRIL_STOCK")
        return records[0]

    product = order["item_id"]
    balance = Decimal(stock(product)["available_qty"])
    floor = next(Decimal(r["safety_stock"]) for r in data["finished_items"] if r["item_id"] == product)
    usable = max(balance - floor, 0) if protect_safety else balance
    need = max(target - usable, Decimal(0))
    leaves = leaf_demand(data, dict(plant=PLANT, at=order["requested_date"], item=product,
                                    unit=order["unit"], quantity=need)) if need else {}
    gaps = {}
    for item, amount in leaves.items():
        row = stock(item)
        if protect_safety:
            available = Decimal(row["available_qty"])
        else:
            available = Decimal(row["on_hand_qty"]) + Decimal(row["in_transit_qty"]) - Decimal(row["reserved_qty"])
        if amount > available:
            gaps[item] = amount - available
    return dict(target=target, production=need, gaps=gaps)


def capacity(data, request):
    center, day = request["center"], request["day"]
    calendar = next(row for row in data["work_center_calendar"] if row["wc_id"] == center and row["work_date"] == day)
    shifts = [row for row in data["work_center_shifts"] if row["wc_id"] == center
              and datetime.fromisoformat(day).isoweekday() in row["available_days"]]
    maintenance = []
    for row in data["work_center_maintenance_schedule"]:
        if row["wc_id"] != center or row["status"] != "PLANNED":
            continue
        for shift in shifts:
            start = max(datetime.fromisoformat(day + " " + shift["start_time"]),
                        datetime.fromisoformat(row["start_datetime"]))
            stop = min(datetime.fromisoformat(day + " " + shift["end_time"]),
                       datetime.fromisoformat(row["end_datetime"]))
            if start < stop:
                maintenance.append((start, stop))
    maintenance.sort()
    merged = []
    for start, stop in maintenance:
        if merged and merged[-1][1] >= start:
            merged[-1] = merged[-1][0], max(merged[-1][1], stop)
        else:
            merged.append((start, stop))
    downtime = sum((stop - start).total_seconds() / 3600 for start, stop in merged)
    if downtime != calendar["maintenance_hours"]:
        raise ValueError("CALENDAR_MAINTENANCE_CONFLICT")
    wo = next(row for row in data["production_orders"] if row["prod_order_id"] == request["order"])
    operations = {row["operation_id"]: row for row in data["operations"] if row["prod_order_id"] == wo["prod_order_id"]}
    predecessors = {item: set() for item in operations}
    for row in data["operation_dependencies"]:
        if row["prod_order_id"] == wo["prod_order_id"]:
            predecessors[row["successor_id"]].add(row["predecessor_id"])
    from graphlib import TopologicalSorter
    return {"net_hours": calendar["available_hours"] + calendar["overtime_hours"] - downtime,
            "ordered_operations": list(TopologicalSorter(predecessors).static_order()), "route": wo["routing_id"]}
