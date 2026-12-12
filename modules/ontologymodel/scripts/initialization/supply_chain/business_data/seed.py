"""Fixed supply-chain seed shared by source SQL, platform SQL and graph projection."""

from datetime import date, timedelta

from .schema import TABLES


def build_rows(observation):
    rows = {name: [] for name in TABLES}

    def add(name, *values):
        columns = (column.name for column in TABLES[name].columns)
        rows[name].append(dict(zip(columns, values, strict=True)))

    observed = observation["instant"].removesuffix("Z").replace("T", " ")
    begin, end = "2026-01-01", "2027-01-01"
    for key, label in (("P-N", "北厂"), ("P-S", "南厂")):
        add("plants", key, label)
    for key, plant, label in (("N-A", "P-N", "北厂主库"), ("N-B", "P-N", "北厂备库"),
                              ("S-A", "P-S", "南厂主库"), ("S-B", "P-S", "南厂备库")):
        add("storage_locations", key, plant, label)

    for num in range(1, 6):
        key = f"C{num:02}"
        add("customers", key, f"样板客户 {num}", "STRATEGIC" if num <= 2 else "STANDARD")
        add("customer_contracts", f"CV-{num:02}", f"CT-{num:02}", 1, key, "P001", "P-N",
            begin, end, "EFFECTIVE", int(num == 1))
    for num in range(1, 6):
        add("suppliers", f"S{num:02}", f"样板供应商 {num}")

    products = ("P001", "P002", "P003", "P004")
    components = tuple(f"M{num:03}" for num in range(1, 16))
    for key in (*products, *components):
        finished = key in products or key == "M001"
        component = key in components
        description = f"供应链物料 {key}"
        add("items", key, description, "MTO" if finished else "COMPONENT", "EA",
            int(finished), int(component), "MAKE" if finished else "BUY")
        if finished:
            add("finished_items", key, description, "MTO", 20, 1)
        if component:
            add("component_items", key, description, "EA", 10)
    qualification_items = ("M005", "M002", "M003", "M004", *components[5:9])
    for num, item in enumerate(qualification_items, 1):
        add("item_suppliers", f"QUAL-{num:02}", item, f"S{((num - 1) % 5) + 1:02}", "P-N",
            begin, end, "APPROVED")
        add("quality_certifications", f"CERT-{num:02}", f"QUAL-{num:02}", begin,
            "2026-05-31" if num == 3 else end, "APPROVED", "SUBSTITUTION")
    add("item_suppliers", "QUAL-S02", "M002", "S02", "P-S", begin, end, "APPROVED")

    # June OTD slice: four delivered, one pending, one version selected outside
    # the period, and one exact end boundary. A separate plant has its own orders.
    for num in range(1, 41):
        north = num <= 7 or num % 2 == 0
        strategic = num <= 7 or num == 9
        customer = f"C{(num - 1) % 2 + 1:02}" if strategic else f"C{num % 3 + 3:02}"
        item = "P001" if num <= 10 else products[num % len(products)]
        day = "2026-06-10" if strategic else "2026-08-15"
        status = "DELIVERED" if num < 5 or num == 9 else "OPEN"
        add("customer_orders", f"SO-{num:03}", customer, item, 60 if num == 1 else 20, "EA",
            day, day, status, "2026-05-20 09:00:00", "P-N" if north else "P-S",
            "STRATEGIC" if strategic else "STANDARD")

    for num, actual in enumerate(("2026-06-09", "2026-06-10", "2026-06-08", "2026-06-13"), 1):
        key = "ATP-001-B" if num == 1 else f"ATP-{num:03}"
        add("atp_commitments", key, f"SO-{num:03}", 2 if num == 1 else 1, "2026-06-10",
            actual, 60 if num == 1 else 20, "EA", "2026-05-26 10:00:00")
    for key, order, version, promise, actual in (
        ("ATP-001-OLD", "SO-001", 1, "2026-06-08", "2026-06-09"),
        ("ATP-001-A", "SO-001", 2, "2026-06-10", "2026-06-14"),
        ("ATP-005", "SO-005", 1, "2026-06-10", None),
        ("ATP-006-A", "SO-006", 1, "2026-06-10", "2026-06-09"),
        ("ATP-006-B", "SO-006", 2, "2026-05-31", "2026-06-09"),
        ("ATP-007", "SO-007", 1, "2026-07-01", "2026-07-01"),
    ):
        add("atp_commitments", key, order, version, promise, actual,
            60 if order == "SO-001" else 20, "EA", "2026-05-25 10:00:00")
    for num in range(8, 41):
        day, actual = ("2026-06-10", "2026-06-09") if num == 9 else ("2026-08-15", None)
        add("atp_commitments", f"ATP-{num:03}", f"SO-{num:03}", 1, day, actual,
            20, "EA", "2026-05-25 10:00:00")
    for num in range(11, 18):
        add("atp_commitments", f"ATP-{num:03}-B", f"SO-{num:03}", 2, "2026-08-20", None,
            20, "EA", "2026-05-27 10:00:00")

    def inventory(key, item, location, on_hand, reserved, in_transit=0, stamp=observed):
        plant = "P-N" if location.startswith("N") else "P-S"
        add("inventory", key, item, plant, location, on_hand, in_transit, reserved, on_hand - reserved,
            10, stamp, "T04_SOURCE", "EA", "OTHER_DEMANDS")

    inventory("INV-01", "M002", "N-A", 50, 10, 45)
    inventory("INV-02", "M002", "N-B", 70, 20, 25)
    inventory("INV-03", "M002", "S-A", 500, 0)
    inventory("INV-04", "M002", "N-A", 999, 0, stamp="2026-05-31 00:00:00")
    inventory("INV-05", "M003", "N-A", 140, 10)
    inventory("INV-06", "M004", "N-A", 120, 0)
    inventory("INV-07", "M005", "N-A", 48, 0)
    for i, item in enumerate((*products, "M001", *components[5:]), 10):
        inventory(f"INV-{i:02}-N", item, "N-A", 20 + i, 0)
        inventory(f"INV-{i:02}-S", item, "S-A", 30 + i, 0)

    def inbound(number, item, quantity, eta, status, location, stamp=observed, supplier="S02"):
        po, key = f"PO-{number:02}", f"IN-{number:02}"
        plant = "P-N" if location.startswith("N") else "P-S"
        add("purchase_orders", po, supplier, item, quantity + 5, eta, status,
            plant, location, "EA", 5, stamp)
        add("inventory_inbound", key, item, "PO", po, eta, quantity, status,
            plant, location, "EA", stamp)

    inbound(1, "M002", 15, "2026-06-04", "SHIPPED", "N-A")
    inbound(2, "M002", 25, "2026-06-08", "SHIPPED", "N-B")
    inbound(3, "M002", 30, "2026-06-10", "CONFIRMED", "N-A")
    inbound(4, "M002", 100, "2026-06-11", "SHIPPED", "N-A")
    inbound(5, "M002", 200, "2026-06-05", "CANCELLED", "N-A")
    inbound(6, "M002", 300, "2026-06-05", "SHIPPED", "S-A")
    inbound(7, "M002", 400, "2026-06-05", "SHIPPED", "N-B", stamp="2026-05-31 00:00:00")
    for i in range(8, 16):
        inbound(i, "M005", i * 2, "2026-06-15", "CONFIRMED", "N-A", supplier="S01")

    def bom(key, item, plant, version="V1", start=begin, stop=end, status="RELEASED"):
        add("bom_headers", key, item, version, plant, start, stop, status)

    bom("BH-01", "P001", "P-N", "V2", "2026-06-01")
    bom("BH-02", "M001", "P-N")
    bom("BH-OLD", "P001", "P-N", stop="2026-06-01")
    bom("BH-S1", "P001", "P-S")
    for num in range(2, 5):
        bom(f"BH-P{num}", f"P{num:03}", "P-N")
    line_specs = (
        ("BL-01", "BH-01", "M001", 1, 0),
        ("BL-02", "BH-01", "M002", 3, 0),
        ("BL-03", "BH-01", "M004", 1, 0),
        ("BL-04", "BH-02", "M003", 2, 0),
        ("BL-05", "BH-02", "M004", 1, 0),
        ("BL-06", "BH-OLD", "M002", 2, 0),
        ("BL-07", "BH-S1", "M002", 1, 0),
    )
    for idx, (key, header, item, quantity, loss) in enumerate(line_specs, 1):
        add("bom_items", key, header, item, quantity, "EA", loss, idx)
    for product in range(2, 5):
        for line in range(1, 7):
            add("bom_items", f"BL-P{product}-{line}", f"BH-P{product}", f"M{line + product + 3:03}",
                line, "EA", "0.0500" if line == 1 else 0, line)
    for i, line, item, status in ((1, "BL-02", "M005", "APPROVED"), (2, "BL-02", "M006", "REJECTED"),
                                  (3, "BL-04", "M006", "APPROVED"), (4, "BL-05", "M007", "APPROVED"),
                                  (5, "BL-03", "M008", "APPROVED")):
        add("bom_alternatives", f"ALT-{i:02}", line, item, "P-N", begin, end, status,
            "0.5000" if i == 1 else 1, "EA")

    for i, plant in enumerate(("P-N", "P-N", "P-N", "P-S", "P-S"), 1):
        wc = f"WC-N{i}" if plant == "P-N" else f"WC-S{i-3}"
        add("work_centers", wc, f"工作中心 {wc}", plant, "ASSEMBLY", 8)
        for day in range(7, 14):
            d = date(2026, 6, day)
            maintenance = int(wc == "WC-N1" and day == 10)
            add("work_center_calendar", f"CAL-{wc}-{day}", wc, d.isoformat(), 8, maintenance, 0)
        add("work_center_shifts", f"SHIFT-{wc}", wc, "DAY", "08:00:00", "16:00:00", [1, 2, 3, 4, 5, 6, 7])
    add("work_center_maintenance_schedule", "MT-01", "WC-N1", "PREVENTIVE",
        "2026-06-10 10:00:00", "2026-06-10 11:00:00", "PLANNED", "主轴例行维护")
    add("work_center_setup_matrix", "SET-01", "WC-N1", "P001", "P002", "0.50")

    for i, item in enumerate(("P001", "P001", "P002", "P003", "P004", "M001"), 1):
        route = f"RT-{i:02}"
        add("routings", route, item, "V2" if i == 1 else "V1", "P-N", begin, end, "APPROVED")
        for j in range(1, 4):
            add("routing_operations", f"RO-{i}-{j}", route, f"WC-N{j}", j, f"工序模板 {i}-{j}", j)
            if j > 1:
                add("routing_operation_dependencies", f"RD-{i}-{j}", route, f"RO-{i}-{j-1}", f"RO-{i}-{j}")
    add("routing_alternatives", "RA-01", "RT-01", "RT-02", "APPROVED")
    for num, order in enumerate((1, 2, 3, 4, 5, 6, 7, 8, 10), 1):
        wo = f"WO-{num:02}"
        day = (date(2026, 6, 10) + timedelta(days=num - 1)).isoformat()
        quantity = 60 if order == 1 else 20
        add("production_orders", wo, f"SO-{order:03}", "P001", quantity, "EA", "P-N", "BH-01", "RT-01",
            f"{day} 08:00:00", f"{day} 16:00:00", "RELEASED")
        for seq in (1, 2):
            key = f"OP-0{seq}" if num == 1 else f"OP-{num:02}-{seq}"
            add("operations", key, wo, f"RO-1-{seq}", f"WC-N{seq}", seq, None, "SCHEDULED")
        predecessor, successor = ("OP-01", "OP-02") if num == 1 else (f"OP-{num:02}-1", f"OP-{num:02}-2")
        add("operation_dependencies", f"OD-{num:02}", wo, predecessor, successor)

    # The precomputed result is an independent delivered sample. It is never built by
    # reading the commitments or the validation oracle. Its scope is not a G grant.
    add("metric_results", "OTD-JUNE-N", "otd-be11-v1-candidate", "P-N", "STRATEGIC", "2026-06-01",
        "2026-07-01", "75.00", "PERCENT", 4, 3, "2026-07-02 00:00:00", "t04-otd-20260702-v1",
        "COMMITTED_DATE", "PLANT_CUSTOMER_GRADE_PERIOD", "P-N/STRATEGIC/2026-06")
    return rows
