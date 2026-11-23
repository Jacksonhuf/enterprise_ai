#!/usr/bin/env python3
"""R22 UAT/SLO crossref + R20 formal SLO + R21 pending recheck triple registration (v1.130)."""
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
    if doc.get("ledger_status") != "R22_UAT_SLO_FORMAL_PENDING_TRIPLE_REGISTRATION_V1130":
        raise SystemExit(
            "ledger_status must be R22_UAT_SLO_FORMAL_PENDING_TRIPLE_REGISTRATION_V1130"
        )
    if doc.get("triple_registration_complete"):
        raise SystemExit("triple_registration_complete must be false in rehearsal")
    for name in doc.get("pilot_docs", []):
        if not (DOC / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
    for script, fixture_key in (
        (
            "validate-r22-joint-uat-slo-signoff-crossref-ledger.py",
            "uat_slo_crossref_ledger_fixture",
        ),
        (
            "validate-runbook-r20-formal-slo-target-shape-ledger.py",
            "formal_slo_target_ledger_fixture",
        ),
        (
            "validate-runbook-r21-slo-signoff-pending-team-adoption-recheck-ledger.py",
            "slo_signoff_pending_recheck_fixture",
        ),
    ):
        subprocess.run(
            [PY, str(ROOT / "scripts" / script), str(FX / doc[fixture_key])],
            check=True,
            cwd=ROOT,
        )
    crossref = json.loads((FX / doc["uat_slo_crossref_ledger_fixture"]).read_text())
    formal = json.loads((FX / doc["formal_slo_target_ledger_fixture"]).read_text())
    pending_recheck = json.loads((FX / doc["slo_signoff_pending_recheck_fixture"]).read_text())
    if crossref.get("slo_signoff_crossref_ready"):
        raise SystemExit("crossref must stay not ready in rehearsal")
    if formal.get("formal_slo_adopted"):
        raise SystemExit("formal_slo_adopted must be false")
    if pending_recheck.get("joint_recheck_passed"):
        raise SystemExit("pending recheck joint_recheck_passed must be false")
    rows = doc.get("registration_rows", [])
    if len(rows) != int(doc.get("expected_registration_count", 0)):
        raise SystemExit("registration_rows count mismatch")
    window = doc.get("release_window_id")
    if pending_recheck.get("release_window_id") != window:
        raise SystemExit("release_window_id must match pending recheck ledger")
    for row in rows:
        if not row.get("registration_documented"):
            raise SystemExit(f"{row.get('registration_id')} must be documented")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: UAT/SLO/formal/pending triple registration ({len(rows)} rows, mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()