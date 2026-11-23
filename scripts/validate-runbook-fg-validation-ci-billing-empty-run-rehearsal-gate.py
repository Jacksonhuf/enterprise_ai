#!/usr/bin/env python3
"""Gate: v1.138 billing empty-run linkage."""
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
    if doc.get("gate_status") != "RUNBOOK_FG_VALIDATION_CI_BILLING_EMPTY_RUN_REHEARSAL_GATE_V1138":
        raise SystemExit("gate_status must be RUNBOOK_FG_VALIDATION_CI_BILLING_EMPTY_RUN_REHEARSAL_GATE_V1138")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-ci-billing-empty-run-linkage-ledger.py"),
            str(FX / doc["billing_empty_run_linkage_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: billing empty-run rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()