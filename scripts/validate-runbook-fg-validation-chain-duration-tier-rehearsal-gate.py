#!/usr/bin/env python3
"""Gate: v1.137 fg-validation chain duration tier registration."""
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
    if doc.get("gate_status") != "RUNBOOK_FG_VALIDATION_CHAIN_DURATION_TIER_REHEARSAL_GATE_V1137":
        raise SystemExit("gate_status must be RUNBOOK_FG_VALIDATION_CHAIN_DURATION_TIER_REHEARSAL_GATE_V1137")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-chain-duration-tier-registration-ledger.py"),
            str(FX / doc["duration_tier_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: fg-validation chain duration tier rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()