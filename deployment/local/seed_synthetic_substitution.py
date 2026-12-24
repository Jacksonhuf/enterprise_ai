"""Seed one clearly marked synthetic ALT_A100_1 qualification candidate.

Only the dedicated acceptance table is written. Existing order/BOM/stock rows
are read and checked, never changed. Reviewer approval and publication are separate.
"""

import argparse
import json
from pathlib import Path
import subprocess

from prepare_inbound_mapping_draft import local_connect


MARKER = "SYNTHETIC_LOCAL_TEST_ONLY"
QUALIFICATION_ID = "SYNTHETIC-Q13-ALT-A100-1"
ROW = {
    "qualification_id": QUALIFICATION_ID,
    "bom_line_id": "BOMI_A100_1",
    "bom_version": "V1",
    "primary_item_id": "COMP_CHIP_X1",
    "alternate_item_id": "COMP_CHIP_X1_ALT",
    "plant_id": "PLANT1",
    "effective_from": "2026-04-01",
    "effective_to": "2026-05-01",
    "primary_unit": "EA",
    "alternate_unit": "EA",
    "primary_units_per_alternate_unit": "1.00000000",
    "decision": "APPROVED",
    "source_ref": MARKER + ":q13-alt-2026-04",
    "source_revision": "synthetic-v1",
}


def inspect(cur):
    cur.execute("""SELECT b.bom_version,b.parent_item_id,b.child_item_id,
                          b.quantity_per,b.scrap_factor,c.base_unit
                     FROM replenishment_bom_lines b
                     JOIN component_items c ON BINARY c.item_id=BINARY b.child_item_id
                    WHERE b.bom_item_id=%s""", ("BOMI_A100_1",))
    bom = cur.fetchone()
    if not bom or (bom[0], bom[1], bom[2]) != ("V1", "FG_A100", "COMP_CHIP_X1"):
        raise ValueError("Source BOM line no longer matches the reviewed scenario")
    cur.execute("""SELECT alt_item_id,substitution_ratio,approval_status,usage_priority
                     FROM bom_alternatives WHERE bom_item_id=%s""", ("BOMI_A100_1",))
    alternatives = cur.fetchall()
    if len(alternatives) != 1 or alternatives[0][:3] != ("COMP_CHIP_X1_ALT", 1.0, "Approved"):
        raise ValueError("Source approval no longer matches the reviewed synthetic case")
    cur.execute("""SELECT inventory_id,plant_id,available_qty,last_updated
                     FROM inventory WHERE item_id=%s AND plant_id=%s""",
                ("COMP_CHIP_X1_ALT", "PLANT1"))
    stock = cur.fetchall()
    if len(stock) != 1 or stock[0][0] != "INV007":
        raise ValueError("Source alternate stock is not the unique reviewed row")
    cur.execute("""SELECT COUNT(*) FROM mcp_substitution_qualification
                    WHERE bom_line_id=%s AND bom_version=%s AND plant_id=%s""",
                ("BOMI_A100_1", "V1", "PLANT1"))
    existing = cur.fetchone()[0]
    return bom, stock[0], existing


def seed(apply):
    with local_connect() as conn, conn.cursor() as cur:
        bom, stock, existing = inspect(cur)
        present = 0
        if existing:
            cur.execute("""SELECT qualification_id,bom_line_id,bom_version,primary_item_id,alternate_item_id,
                                  plant_id,effective_from,effective_to,primary_unit,alternate_unit,
                                  primary_units_per_alternate_unit,decision,source_ref,source_revision
                             FROM mcp_substitution_qualification
                            WHERE bom_line_id=%s AND bom_version=%s AND plant_id=%s""",
                        ("BOMI_A100_1", "V1", "PLANT1"))
            present = cur.fetchall()
            expected = tuple(ROW[k] for k in (
                "qualification_id", "bom_line_id", "bom_version", "primary_item_id", "alternate_item_id",
                "plant_id", "effective_from", "effective_to", "primary_unit", "alternate_unit",
                "primary_units_per_alternate_unit", "decision", "source_ref", "source_revision"))
            if len(present) != 1 or tuple(str(v) for v in present[0]) != tuple(str(v) for v in expected):
                raise ValueError("Existing qualification differs from the exact synthetic candidate")
        result = {"applied": False, "row": ROW, "existing_exact": bool(present),
                  "based_on": {"bom": list(bom[:5]), "stock": list(map(str, stock))},
                  "source_bom_units": bom[5]}
        if not apply or present:
            return result
        cur.execute("""INSERT INTO mcp_substitution_qualification
            (qualification_id,bom_line_id,bom_version,primary_item_id,alternate_item_id,plant_id,
             effective_from,effective_to,primary_unit,alternate_unit,primary_units_per_alternate_unit,
             decision,source_ref,source_revision)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    tuple(ROW[k] for k in ROW))
        cur.execute("SELECT COUNT(*) FROM mcp_substitution_qualification")
        if cur.fetchone()[0] != 1:
            raise ValueError("Acceptance table must contain only this reviewed synthetic row")
        conn.commit()
        return {**result, "applied": True}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--apply-synthetic", action="store_true")
    args = cli.parse_args()
    print(json.dumps(seed(args.apply_synthetic), default=str, sort_keys=True))
