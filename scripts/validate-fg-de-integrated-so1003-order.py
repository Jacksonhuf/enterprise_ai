#!/usr/bin/env python3
"""R19 v1.134: SO1003 synthetic order fixture vs integrated replenishment-gap boundary."""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    path = Path(sys.argv[1])
    doc = json.loads(path.read_text())
    if doc.get("fixture_status") != "FG_DE_INTEGRATED_SO1003_ORDER_V134":
        raise SystemExit("fixture_status must be FG_DE_INTEGRATED_SO1003_ORDER_V134")
    if not doc.get("synthetic_only"):
        raise SystemExit("synthetic_only must be true")
    order_id = doc.get("order_id")
    if order_id != "SO1003":
        raise SystemExit("order_id must be SO1003")
    csv_path = ROOT / "ontoexec/data/raw/customer_orders.csv"
    if not csv_path.is_file():
        raise SystemExit("missing customer_orders.csv")
    row = None
    with csv_path.open(encoding="utf-8-sig") as handle:
        for item in csv.DictReader(handle):
            if item.get("order_id") == order_id:
                row = item
                break
    if row is None:
        raise SystemExit("SO1003 not found in customer_orders.csv")
    expected = doc.get("expected_order_shape", {})
    for key, val in expected.items():
        actual = row.get(key)
        if key == "quantity":
            if float(actual) != float(val):
                raise SystemExit(f"quantity mismatch: {actual} vs {val}")
        elif str(actual) != str(val):
            raise SystemExit(f"{key} mismatch: {actual} vs {val}")
    allowed = doc.get("replenishment_gap_allowed_order_ids", [])
    if "SO1003" in allowed:
        raise SystemExit("SO1003 must not be in replenishment_gap_allowed_order_ids")
    if "SO1002" not in allowed:
        raise SystemExit("SO1002 must remain sole replenishment-gap order")
    fg_support = ROOT / "ontoexec/app/fg_support.py"
    text = fg_support.read_text(encoding="utf-8")
    if '"enum": ["SO1002"]' not in text:
        raise SystemExit("replenishment-gap input_schema must enum SO1002 only")
    commit_path = ROOT / doc.get(
        "delivery_commit_fixture",
        "ontoexec/contracts/examples/service_definition.delivery_commit.json",
    )
    if not commit_path.is_file():
        raise SystemExit("missing delivery_commit contract example")
    commit = json.loads(commit_path.read_text(encoding="utf-8"))
    expect = doc.get("delivery_commit_bootstrap_expect", {})
    tests = commit.get("tests") or []
    match = next(
        (
            t
            for t in tests
            if (t.get("given") or {}).get("order_id") == expect.get("order_id")
        ),
        None,
    )
    if not match:
        raise SystemExit("delivery_commit contract must document SO1003 case")
    if match.get("expect", {}).get("can_commit") is not expect.get("can_commit"):
        raise SystemExit("SO1003 delivery_commit expectation mismatch")
    print("OK: integrated SO1003 order fixture (synthetic, separate from SO1002 gap)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()