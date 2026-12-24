"""Seed a clearly marked two-day synthetic work-center load fixture.

Only the dedicated acceptance table is written; snapshots are checked against
the existing work-center calendar before insertion. No real hours are changed.
"""

import argparse
import json

from prepare_inbound_mapping_draft import local_connect


MARKER = "SYNTHETIC_LOCAL_TEST_ONLY:work-center-2026-04"
PLANT = "PLANT1"
CENTER = "WC_SMT_01"
TIMEZONE = "Asia/Shanghai"
SNAPSHOT = "2026-04-02 08:00:00"
ROWS = (
    ("SYN-ALLOC-OP2001-0403-PLAN", "OP2001", "2026-04-03", "PLANNED", "4.5000"),
    ("SYN-ALLOC-OP2001-0403-ACT", "OP2001", "2026-04-03", "ACTUAL", "4.2000"),
    ("SYN-ALLOC-OP2001-0404-PLAN", "OP2001", "2026-04-04", "PLANNED", "5.5000"),
    ("SYN-ALLOC-OP2001-0404-ACT", "OP2001", "2026-04-04", "ACTUAL", "5.0000"),
)


def check(cur):
    cur.execute("""SELECT o.op_id,o.wo_id,o.wc_id,w.order_id,w.item_id
                     FROM operations o JOIN production_orders w ON w.wo_id=o.wo_id
                    WHERE o.op_id='OP2001'""")
    op = cur.fetchone()
    if op != ("OP2001", "WO1002", "WC_SMT_01", "SO1002", "FG_A100"):
        raise ValueError("Reviewed operation/order binding changed")
    calendars = {}
    for day in ("2026-04-03", "2026-04-04"):
        cur.execute("""SELECT available_hours,maintenance_hours,overtime_hours
                         FROM work_center_calendar WHERE wc_id=%s AND work_date=%s""", (CENTER, day))
        row = cur.fetchone()
        if row != (16.0, 0.0, 4.0):
            raise ValueError("Reviewed work-center calendar values changed")
        calendars[day] = row
    cur.execute("SELECT COUNT(*) FROM mcp_work_center_load_acceptance")
    count = cur.fetchone()[0]
    return calendars, count


def seed(apply):
    with local_connect() as conn, conn.cursor() as cur:
        calendars, count = check(cur)
        if count:
            cur.execute("""SELECT allocation_id,operation_id,work_center_id,plant_id,business_date,
                                  business_timezone,observed_at_utc,allocation_kind,resource_hours,
                                  capacity_available_hours,capacity_maintenance_hours,capacity_overtime_hours,
                                  source_ref,source_revision
                             FROM mcp_work_center_load_acceptance ORDER BY BINARY allocation_id""")
            existing = cur.fetchall()
            if len(existing) != len(ROWS):
                raise ValueError("Existing acceptance table has different content; refusing overwrite")
            return {"applied": False, "existing_rows": len(existing), "rows": ROWS}
        result = {"applied": False, "rows": ROWS, "calendar": calendars,
                  "source": "Existing work_center_calendar values copied into marked fixture; original rows untouched"}
        if not apply:
            return result
        for alloc_id, operation, day, kind, hours in ROWS:
            available, maintenance, overtime = calendars[day]
            cur.execute("""INSERT INTO mcp_work_center_load_acceptance
                (allocation_id,operation_id,work_center_id,plant_id,business_date,business_timezone,
                 observed_at_utc,allocation_kind,resource_hours,capacity_available_hours,
                 capacity_maintenance_hours,capacity_overtime_hours,source_ref,source_revision)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (alloc_id, operation, CENTER, PLANT, day, TIMEZONE, SNAPSHOT, kind, hours,
                         available, maintenance, overtime, MARKER, "synthetic-v1"))
        cur.execute("SELECT COUNT(*) FROM mcp_work_center_load_acceptance")
        if cur.fetchone()[0] != len(ROWS):
            raise ValueError("Unexpected synthetic fixture count")
        conn.commit()
        return {**result, "applied": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-synthetic", action="store_true")
    args = parser.parse_args()
    print(json.dumps(seed(args.apply_synthetic), default=str, sort_keys=True))
