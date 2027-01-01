"""N-02. Narrow independent source audit only. No C2 fallback, publication or production API."""

import argparse
from datetime import datetime

from .local_02_stock import Stock, StockChannels, BATCH, k, mg, r, require
from .validation.local_verify import TABLES, normalized


CAPACITY = ("production_orders", "operations", "work_center_calendar", "work_center_maintenance_schedule")
BOM = ("items", "bom_headers", "bom_items", "routings", "routing_operations", "routing_operation_dependencies")


class CapacityReads(mg.Connections):
    # Existing identities cover shifts. The order dependency only exists at origin.
    domains = {
        "erp_capacity_ro": ("ontology_demo_database", dict.fromkeys((*CAPACITY, "operation_dependencies"), ("SELECT",))),
        "facts_capacity_ro": ("cognitive_platform_data", dict.fromkeys(CAPACITY, ("SELECT",))),
    }


FILTERS = {
    "items": "item_id IN ('P001','M001','M002','M003','M004')",
    "bom_headers": "plant_id='P-N' AND item_id IN ('P001','M001','M002','M003','M004')",
    "bom_items": "bom_id IN ('BH-01','BH-02')",
    "routings": "routing_id='RT-01'",
    "routing_operations": "routing_id='RT-01'",
    "routing_operation_dependencies": "routing_id='RT-01'",
    "inventory": "plant_id='P-N' AND item_id IN ('M002','M003','M004') AND last_updated='2026-06-01 00:00:00'",
    "inventory_inbound": "plant_id='P-N' AND item_id IN ('M002','M003','M004') AND observed_at='2026-06-01 00:00:00'",
    "production_orders": "prod_order_id='WO-01' AND plant_id='P-N'",
    "operations": "prod_order_id='WO-01'",
    "operation_dependencies": "prod_order_id='WO-01'",
    "work_center_calendar": "wc_id='WC-N1' AND work_date='2026-06-10'",
    "work_center_shifts": "wc_id='WC-N1'",
    "work_center_maintenance_schedule": ("wc_id='WC-N1' AND start_datetime<'2026-06-11 00:00:00' "
                                         "AND end_datetime>'2026-06-10 00:00:00'"),
}


def read(db, domain, tables, seed):
    data = {}
    with db(domain) as conn, conn.cursor() as cur:
        conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
        for table in tables:
            spec = TABLES[table]
            columns = ",".join(f"`{c.name}`" for c in spec.columns)
            rows = mg.query(cur, f"SELECT {columns} FROM `{table}` WHERE {FILTERS[table]} ORDER BY {spec.key} LIMIT 65")
            require(len(rows) < 65, "Audit range exceeded")
            known = {x[spec.key]: x for x in seed[table]}
            data[table] = []
            for raw in rows:
                expected = known[raw[0]]
                row = {c.name: normalized(val, expected[c.name], c.sql_type)
                       for c, val in zip(spec.columns, raw, strict=True)}
                require(row == expected, "Independent row drift " + table)
                data[table].append(row)
    return data


def compare(rows, scenarios, oracle, seed):
    request = scenarios["SC-04"]
    leaves = mg.scenarios.leaf_demand(rows, request, budget=100)
    require(leaves == oracle["SC-04"]["leaves"], "BOM or loss differs")
    projected, missing = {}, {}
    # Both snapshots must cover the fixed inbound range, including cancelled and late rows.
    stock = scenarios["SC-02"]
    observed = stock["observation"].removesuffix("Z").replace("T", " ")

    def inbound(data):
        return sorted((row for row in data["inventory_inbound"] if row["plant_id"] == stock["plant"]
                       and row["item_id"] in leaves and row["observed_at"] == observed),
                      key=lambda row: row["inbound_id"])

    require(inbound(rows) == inbound(seed), "Incomplete inbound coverage")
    for item, need in leaves.items():
        balances = mg.scenarios.stock_sets(rows, dict(stock, item=item))
        totals = mg.scenarios.stock_result(balances, need, complete_empty_as_zero=True)
        projected[item], missing[item] = totals["projected"], totals["short"]
    require(missing == oracle["SC-04"]["short"], "Wrong leaf coverage")
    print("SC-04 audit only", leaves, projected, missing)

    request = scenarios["SC-07"]
    order, = rows["production_orders"]
    route, = rows["routings"]
    shift, = rows["work_center_shifts"]
    calendar, = rows["work_center_calendar"]
    day = request["day"]
    start, end = (datetime.fromisoformat(day + " " + shift[x]) for x in ("start_time", "end_time"))
    require(start.isoweekday() in shift["available_days"] and
            (end - start).total_seconds() == 3600 * calendar["available_hours"], "Shift hours differ")
    require(route["routing_id"] == order["routing_id"] and route["status"] == "APPROVED"
            and route["effective_from"] <= day < route["effective_to"]
            and route["item_id"] == order["item_id"] and route["plant_id"] == order["plant_id"], "Wrong route")
    templates = {row["routing_operation_id"]: row for row in rows["routing_operations"]}
    actual = {row["operation_id"]: row["routing_operation_id"] for row in rows["operations"]}
    require(all(templates[o["routing_operation_id"]]["wc_id"] == o["wc_id"] for o in rows["operations"]),
            "Wrong operation assignment")
    links = {(d["predecessor_id"], d["successor_id"]) for d in rows["operation_dependencies"]}
    template_links = {(d["predecessor_id"], d["successor_id"]) for d in rows["routing_operation_dependencies"]}
    require(links == {("OP-01", "OP-02")} and all((actual[a], actual[b]) in template_links for a, b in links),
            "Missing actual dependency")
    result = mg.scenarios.capacity(rows, request)
    require(result == oracle["SC-07"], "Wrong capacity")
    print("SC-07 audit only", result, shift["start_time"], shift["end_time"],
          [(x["maintenance_id"], x["start_datetime"], x["end_datetime"])
           for x in rows["work_center_maintenance_schedule"]], "template/order", len(templates), len(actual))


def audit(enroll):
    h = Stock()
    h.ready()
    stage = "n02-audit"
    require(h.manifest["observation"]["batch"] == BATCH, "Batch drift")
    accounts = {mg.account(d): sorted(tables) for d, (_, tables) in CapacityReads.domains.items()}
    body = dict(batch=BATCH, filters=FILTERS, logins=accounts, subject=h.subject, purpose="independent-audit")
    if enroll:
        h.consent(stage, body, "N-02 本人批准原双身份本机专项独立对账。P-N / 2026-06-10。"
                  "\nP001 × 60、两级 BOM、M002/003/004 于 06-01 库存和在途、WO-01 路由与实际工序、WC-N1 时段及维护。"
                  "\n复用来源、库存及两侧班次账号。仅缺失时新增下列回环 SELECT，其他表不授权。"
                  "\n" + str(accounts) + "\n非生产供给，不写数据、不发布，不延长原期限。")
    def valid():
        return h.accepted(stage, body) and h.ready()
    action = "local.specialty.read"
    scope = "audit/" + r.checksum(body)
    h.policy.reads[action] = valid
    h.auth.allow(action, "local.audit", scope)
    check = mg.AccessControl(h.auth, h.policy)
    request = mg.AccessRequest(action, "local.audit", frozenset({scope}))
    check.authorize(h.e, request)
    _, graph, _, names, _ = mg.graph.inputs()
    mg.graph.approve_read(h.active, names, graph, False)
    lineage = mg.graph.lineage(h.active, names, enroll=False)
    stock = mg.readonly_channels(h.active, False, StockChannels, h.prefix)
    capacity = mg.readonly_channels(h.active, enroll and h.accepted(stage, body, writing=True), CapacityReads, "05n-")
    mg.verify_connection(h.active.read, "erp_ro", "")
    seed = mg.build_rows(h.manifest["observation"])
    def observe():
        check.authorize(h.e, request)
        require(h.auth.graph(), "Lineage withdrawn")
        rows = read(lineage, mg.graph.DOMAIN, BOM, seed)
        for side in ("erp", "facts"):
            check.authorize(h.e, request)
            domain = side + "_capacity_ro"
            part = read(capacity, domain, capacity.domains[domain][1], seed)
            part.update(read(h.active.read, side + "_ro", ("work_center_shifts",), seed))
            part.update(read(stock, side + "_stock_ro", ("inventory", "inventory_inbound"), seed))
            for name, values in part.items():
                require(rows.setdefault(name, values) == values, "Independent origin and held rows differ")
        return rows
    rows = observe()
    require(rows == observe() and valid() and h.auth.graph(), "Observation changed")
    check.authorize(h.e, request)
    print("audit", scope, r.checksum(rows), {k: len(v) for k, v in rows.items()})
    compare(rows, h.data["scenarios/scenarios"], h.data["scenarios/independent-oracle"], seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("enroll", "verify"))
    parser.add_argument("--confirm-local-development", required=True, action="store_true")
    args = parser.parse_args()
    with k.daily.serialized():
        audit(args.mode == "enroll")
