#!/usr/bin/env python3
"""R19 v1.136: read-only probe — SO1003 case on delivery-commit contract (no execution)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = (
    ROOT / "ontoexec/contracts/examples/service_definition.delivery_commit.json"
)
ORDER_FIXTURE = (
    ROOT / "docs/development/fixtures/fg-de-integrated-so1003-order-v1.134.json"
)


def main() -> None:
    if not CONTRACT.is_file():
        raise SystemExit("missing delivery_commit contract example")
    defn = json.loads(CONTRACT.read_text(encoding="utf-8"))
    if defn.get("service_id") != "svc.delivery.commit-check":
        raise SystemExit("unexpected delivery-commit service_id")
    tests = defn.get("tests") or []
    so1003 = next(
        (t for t in tests if (t.get("given") or {}).get("order_id") == "SO1003"),
        None,
    )
    if not so1003:
        raise SystemExit("contract must document SO1003 rehearsal case")
    if so1003.get("expect", {}).get("can_commit") is not False:
        raise SystemExit("SO1003 delivery-commit expect.can_commit must be false")
    order_doc = json.loads(ORDER_FIXTURE.read_text(encoding="utf-8"))
    if order_doc.get("order_id") != "SO1003":
        raise SystemExit("order fixture must be SO1003")
    if not order_doc.get("synthetic_only"):
        raise SystemExit("order fixture must remain synthetic_only")
    print("OK: SO1003 delivery-commit contract read-only probe")
    print(f"  case: {so1003.get('name', 'SO1003')}")


if __name__ == "__main__":
    main()