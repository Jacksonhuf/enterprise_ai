"""Seed one clearly marked synthetic ATP plan scenario for SO1002."""

import argparse
import json

from prepare_inbound_mapping_draft import local_connect


MARKER = "SYNTHETIC_LOCAL_TEST_ONLY:atp-plan-2026-04"
ROWS = (
    ("SYN-LOW-ONTIME", "SYN-RECEIPT-LOW", "SO1002", "2026-04-02", "250.0000", "1250.0000", "CNY", "synthetic://atp/low-ontime"),
    ("SYN-MID-ONTIME", "SYN-RECEIPT-MID", "SO1002", "2026-04-01", "260.0000", "1400.0000", "CNY", "synthetic://atp/mid-ontime"),
    ("SYN-LATE", "SYN-RECEIPT-LATE", "SO1002", "2026-04-05", "300.0000", "800.0000", "CNY", "synthetic://atp/late"),
    ("SYN-PARTIAL", "SYN-RECEIPT-PARTIAL", "SO1002", "2026-04-02", "100.0000", "300.0000", "CNY", "synthetic://atp/partial"),
)
AS_OF = "2026-04-01"
REQUESTED_ON = "2026-04-02"
QUANTITY = "250"


def seed(apply):
    with local_connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT wo_id,order_id FROM production_orders WHERE order_id='SO1002'")
        if cur.fetchall() != [("WO1002", "SO1002")]:
            raise ValueError("Reviewed order/work-order mapping changed")
        cur.execute("SELECT COUNT(*) FROM mcp_atp_plan_acceptance")
        count = cur.fetchone()[0]
        if count:
            cur.execute("SELECT plan_id,receipt_id,order_id,available_on,quantity,incremental_cost,currency,evidence_ref,source_ref,source_revision FROM mcp_atp_plan_acceptance ORDER BY BINARY plan_id")
            existing = cur.fetchall()
            if len(existing) != len(ROWS):
                raise ValueError("Existing ATP acceptance table differs; refusing overwrite")
            return {"applied": False, "existing_rows": len(existing), "rows": ROWS, "as_of": AS_OF,
                    "requested_on": REQUESTED_ON, "quantity": QUANTITY}
        if not apply:
            return {"applied": False, "rows": ROWS, "as_of": AS_OF, "requested_on": REQUESTED_ON,
                    "quantity": QUANTITY, "source": "All values are intentionally synthetic alternatives"}
        for row in ROWS:
            cur.execute("""INSERT INTO mcp_atp_plan_acceptance
                (plan_id,receipt_id,order_id,available_on,quantity,incremental_cost,currency,
                 evidence_ref,source_ref,source_revision)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", row + (MARKER, "synthetic-v1"))
        cur.execute("SELECT COUNT(*) FROM mcp_atp_plan_acceptance")
        if cur.fetchone()[0] != len(ROWS):
            raise ValueError("Unexpected synthetic ATP plan count")
        conn.commit()
        return {"applied": True, "rows": ROWS, "as_of": AS_OF, "requested_on": REQUESTED_ON, "quantity": QUANTITY}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-synthetic", action="store_true")
    args = parser.parse_args()
    print(json.dumps(seed(args.apply_synthetic), default=str, sort_keys=True))
