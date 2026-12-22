"""Check a qualification export against the local BOM; no writes or grants."""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from app.substitution_calculation import BomLineScope
from app.substitution_source import FIELDS, qualify
from probe_supplier_performance_candidate import mysql_rows


KEY = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


def validate(rows, bom, stock):
    """Validate identity and units; upstream must still attest the source and scope."""
    seen = set()
    windows = {}
    if not rows or len(rows) > 1000:
        raise ValueError("Expected 1–1000 source rows")
    for index, row in enumerate(rows, 2):
        try:
            if type(row) is not dict or set(row) != FIELDS:
                raise ValueError
            if any(not isinstance(row[key], str) or not KEY.fullmatch(row[key]) for key in (
                    "qualification_id", "bom_line_id", "primary_item_id", "alternate_item_id", "plant_id")):
                raise ValueError
            if any(not isinstance(row[key], str) or not 1 <= len(row[key]) <= limit for key, limit in (
                    ("source_ref", 255), ("source_revision", 64), ("primary_unit", 30), ("alternate_unit", 30))):
                raise ValueError
            approval, _ = qualify(row, bom)
            if approval.approval_id in seen or (approval.alternate_item_id, approval.plant_id) not in stock:
                raise ValueError
            seen.add(approval.approval_id)
            scope = (approval.line.line_id, approval.line.bom_version, approval.plant_id, approval.alternate_item_id)
            for start, end in windows.setdefault(scope, []):
                if start < approval.effective_to and approval.effective_from < end:
                    raise ValueError
            windows[scope].append((approval.effective_from, approval.effective_to))
            ratio = Decimal(row["primary_units_per_alternate_unit"])
            if ratio >= Decimal("1e10") or ratio.as_tuple().exponent < -8:
                raise ValueError
        except (TypeError, ValueError, InvalidOperation):
            raise ValueError(f"Row {index}: duplicate, ambiguous or inconsistent qualification, source, BOM, unit or stock") from None
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    args = parser.parse_args()
    if args.csv_file.stat().st_size > 1_000_000:
        parser.error("Export exceeds the size limit")
    with args.csv_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if len(reader.fieldnames or ()) != len(FIELDS) or set(reader.fieldnames) != FIELDS:
            parser.error("Export headers must match the qualification contract")
        rows = list(reader)
    source = mysql_rows("SELECT b.bom_item_id,b.bom_version,b.parent_item_id,b.child_item_id,m.base_unit "
                        "FROM replenishment_bom_lines b JOIN component_items m ON BINARY m.item_id=BINARY b.child_item_id "
                        "WHERE m.base_unit IS NOT NULL AND m.base_unit<>''")
    bom = {r[0]: BomLineScope(*r) for r in source}
    if len(bom) != len(source):
        raise ValueError("Authoritative BOM identities are not unique")
    stock = set(mysql_rows("SELECT DISTINCT item_id,plant_id FROM inventory"))
    print(f"{validate(rows, bom, stock)} rows pass local structure checks; not an approval or runtime grant")


if __name__ == "__main__":
    main()
