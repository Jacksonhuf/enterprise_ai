#!/usr/bin/env python3
"""Gate: v1.136 fg-validation chain budget registration."""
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
    if doc.get("gate_status") != "RUNBOOK_FG_VALIDATION_CHAIN_BUDGET_REHEARSAL_GATE_V1136":
        raise SystemExit("gate_status must be RUNBOOK_FG_VALIDATION_CHAIN_BUDGET_REHEARSAL_GATE_V1136")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-chain-budget-registration-ledger.py"),
            str(FX / doc["chain_budget_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: fg-validation chain budget rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()