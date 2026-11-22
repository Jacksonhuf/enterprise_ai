#!/usr/bin/env python3
"""Gate: R21 SLO pending recheck with v1.80 team adoption gate (v1.81)."""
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
    if doc.get("gate_status") != "R21_SLO_SIGNOFF_PENDING_TEAM_ADOPTION_REHEARSAL_GATE_V181":
        raise SystemExit(
            "gate_status must be R21_SLO_SIGNOFF_PENDING_TEAM_ADOPTION_REHEARSAL_GATE_V181"
        )
    subprocess.run(
        [
            PY,
            str(
                ROOT
                / "scripts/validate-runbook-r21-slo-signoff-pending-team-adoption-recheck-ledger.py"
            ),
            str(FX / doc["slo_signoff_pending_adoption_recheck_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r20-slo-team-adoption-rehearsal-gate.py"),
            str(FX / doc["slo_team_adoption_gate_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    parent = json.loads((FX / doc["slo_team_adoption_gate_fixture"]).read_text())
    if parent.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.80 team adoption gate")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: R21 SLO pending / team adoption rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()