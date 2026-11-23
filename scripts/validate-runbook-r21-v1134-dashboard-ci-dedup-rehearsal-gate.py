#!/usr/bin/env python3
"""Gate: v1.135 dashboard CI dedup audit ledger."""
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
    if doc.get("gate_status") != "R21_DASHBOARD_V1134_CI_DEDUP_REHEARSAL_GATE_V1135":
        raise SystemExit("gate_status must be R21_DASHBOARD_V1134_CI_DEDUP_REHEARSAL_GATE_V1135")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r21-v1134-dashboard-ci-dedup-audit-ledger.py"),
            str(FX / doc["ci_dedup_audit_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: dashboard CI dedup rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()