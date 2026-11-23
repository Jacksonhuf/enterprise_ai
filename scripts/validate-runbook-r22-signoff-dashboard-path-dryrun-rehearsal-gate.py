#!/usr/bin/env python3
"""Gate: v1.133 dashboard-path recheck with v1.132 signoff-path joint gate."""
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
    if doc.get("gate_status") != "R22_SIGNOFF_DASHBOARD_PATH_DRYRUN_REHEARSAL_GATE_V1133":
        raise SystemExit(
            "gate_status must be R22_SIGNOFF_DASHBOARD_PATH_DRYRUN_REHEARSAL_GATE_V1133"
        )
    subprocess.run(
        [
            PY,
            str(
                ROOT / "scripts/validate-runbook-r22-signoff-dashboard-path-dryrun-recheck-ledger.py"
            ),
            str(FX / doc["signoff_dashboard_path_recheck_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    parent = json.loads((FX / doc["signoff_path_joint_gate_fixture"]).read_text())
    if parent.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.132 signoff-path gate")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: signoff-path / dashboard-path dry-run rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()