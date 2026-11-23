#!/usr/bin/env python3
"""Validate SO1003 smoke probe fixture and run lightweight boundary probe."""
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
    if doc.get("probe_status") != "FG_DE_INTEGRATED_SO1003_SMOKE_PROBE_V135":
        raise SystemExit("probe_status must be FG_DE_INTEGRATED_SO1003_SMOKE_PROBE_V135")
    order_fx = FX / doc["order_fixture"]
    if not order_fx.is_file():
        raise SystemExit("missing order fixture")
    subprocess.run(
        [PY, str(ROOT / "scripts/validate-fg-de-integrated-so1003-order.py"), str(order_fx)],
        check=True,
        cwd=ROOT,
    )
    probe = ROOT / doc["probe_script"]
    if not probe.is_file():
        raise SystemExit("missing probe script")
    subprocess.run([PY, str(probe)], check=True, cwd=ROOT)
    print("OK: SO1003 integrated smoke probe fixture")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()