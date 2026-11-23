#!/usr/bin/env python3
"""Gate: v1.139 delivery-commit ensure_data_plane registration."""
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
    if doc.get("gate_status") != "RUNBOOK_FG_VALIDATION_DELIVERY_COMMIT_ENSURE_DATA_PLANE_REHEARSAL_GATE_V1139":
        raise SystemExit("gate_status mismatch")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-delivery-commit-ensure-data-plane-registration-ledger.py"),
            str(FX / doc["ensure_data_plane_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    print("OK: delivery-commit ensure_data_plane rehearsal gate")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()