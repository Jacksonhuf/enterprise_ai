#!/usr/bin/env python3
"""Gate: v1.130 triple registration with v1.81 pending/adoption gate (same window)."""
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
    if doc.get("gate_status") != "R22_UAT_SLO_FORMAL_PENDING_TRIPLE_REHEARSAL_GATE_V1130":
        raise SystemExit(
            "gate_status must be R22_UAT_SLO_FORMAL_PENDING_TRIPLE_REHEARSAL_GATE_V1130"
        )
    subprocess.run(
        [
            PY,
            str(
                ROOT
                / "scripts/validate-runbook-r22-uat-slo-formal-pending-triple-registration-ledger.py"
            ),
            str(FX / doc["triple_registration_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(
                ROOT
                / "scripts/validate-runbook-r21-slo-signoff-pending-team-adoption-rehearsal-gate.py"
            ),
            str(FX / doc["slo_signoff_pending_adoption_gate_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    parent = json.loads((FX / doc["slo_signoff_pending_adoption_gate_fixture"]).read_text())
    if parent.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.81 pending/adoption gate")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: UAT/SLO/formal/pending triple rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()