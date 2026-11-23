#!/usr/bin/env python3
"""Gate: v1.134 linkage registration with v1.133 dashboard dry-run gate."""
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
    if doc.get("gate_status") != "R21_DASHBOARD_V1133_V165_LINKAGE_REHEARSAL_GATE_V1134":
        raise SystemExit(
            "gate_status must be R21_DASHBOARD_V1133_V165_LINKAGE_REHEARSAL_GATE_V1134"
        )
    subprocess.run(
        [
            PY,
            str(
                ROOT
                / "scripts/validate-runbook-r21-dashboard-v1133-v165-linkage-registration-ledger.py"
            ),
            str(FX / doc["linkage_registration_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    parent = json.loads((FX / doc["signoff_dashboard_path_dryrun_gate_fixture"]).read_text())
    if parent.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.133 dashboard dry-run gate")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: v1133/v165 dashboard linkage rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()