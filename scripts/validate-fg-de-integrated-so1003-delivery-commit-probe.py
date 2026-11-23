#!/usr/bin/env python3
"""Validate SO1003 delivery-commit read-only probe fixture."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "docs/development/fixtures"
PY = sys.executable


def main() -> None:
    path = Path(sys.argv[1])
    doc = json.loads(path.read_text())
    if doc.get("probe_status") != "FG_DE_INTEGRATED_SO1003_DELIVERY_COMMIT_PROBE_V136":
        raise SystemExit("probe_status must be FG_DE_INTEGRATED_SO1003_DELIVERY_COMMIT_PROBE_V136")
    if not doc.get("read_only"):
        raise SystemExit("read_only must be true")
    contract = ROOT / doc["delivery_commit_contract"]
    if not contract.is_file():
        raise SystemExit("missing delivery_commit contract")
    subprocess.run(
        [PY, str(ROOT / "scripts/validate-fg-de-integrated-so1003-order.py"), str(FX / doc["order_fixture"])],
        check=True,
        cwd=ROOT,
    )
    subprocess.run([PY, str(ROOT / doc["probe_script"])], check=True, cwd=ROOT)
    print("OK: SO1003 delivery-commit read-only probe fixture")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()