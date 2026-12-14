#!/usr/bin/env python3
"""R21 SLO signoff pending + R20 team adoption same-window recheck (v1.81)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "docs/development/fixtures"
DOC = ROOT / "docs/development"
PY = sys.executable


def main() -> None:
    path = Path(sys.argv[1])
    doc = json.loads(path.read_text())
    if doc.get("ledger_status") != "R21_SLO_SIGNOFF_PENDING_TEAM_ADOPTION_RECHECK_V181":
        raise SystemExit(
            "ledger_status must be R21_SLO_SIGNOFF_PENDING_TEAM_ADOPTION_RECHECK_V181"
        )
    if doc.get("joint_recheck_passed"):
        raise SystemExit("joint_recheck_passed must be false in rehearsal")
    for name in doc.get("pilot_docs", []):
        if not (DOC / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-r21-slo-signoff-record.py"),
            str(FX / doc["slo_signoff_pending_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r20-slo-team-adoption-shape-ledger.py"),
            str(FX / doc["slo_team_adoption_ledger_fixture"]),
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
    pending = json.loads((FX / doc["slo_signoff_pending_fixture"]).read_text())
    if pending.get("record_status") != "PENDING_TEAM_SIGN":
        raise SystemExit("slo signoff record must be PENDING_TEAM_SIGN")
    adoption = json.loads((FX / doc["slo_team_adoption_ledger_fixture"]).read_text())
    adoption_gate = json.loads((FX / doc["slo_team_adoption_gate_fixture"]).read_text())
    window = doc.get("release_window_id")
    if adoption.get("release_window_id") != window:
        raise SystemExit("release_window_id must match adoption ledger")
    if adoption_gate.get("release_window_id") != window:
        raise SystemExit("release_window_id must match adoption gate")
    if adoption.get("team_slo_adopted"):
        raise SystemExit("team_slo_adopted must be false")
    items = doc.get("recheck_items", [])
    if len(items) != int(doc.get("expected_recheck_count", 0)):
        raise SystemExit("recheck_items count mismatch")
    for item in items:
        if item.get("recheck_executed"):
            raise SystemExit(f"{item.get('recheck_id')} recheck_executed must be false")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: R21 SLO pending / team adoption recheck ledger ({len(items)} items, mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()