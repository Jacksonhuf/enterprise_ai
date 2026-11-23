#!/usr/bin/env python3
"""R22 v1.130 triple registration ↔ UAT signoff dry-run same-window recheck (v1.131)."""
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
    if doc.get("ledger_status") != "R22_TRIPLE_REG_SIGNOFF_DRYRUN_RECHECK_V1131":
        raise SystemExit("ledger_status must be R22_TRIPLE_REG_SIGNOFF_DRYRUN_RECHECK_V1131")
    if doc.get("joint_recheck_passed"):
        raise SystemExit("joint_recheck_passed must be false in rehearsal")
    for name in doc.get("pilot_docs", []):
        if not (DOC / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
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
            str(ROOT / "scripts/validate-r22-real-human-uat-signoff-dryrun-ledger.py"),
            str(FX / doc["uat_signoff_dryrun_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    triple = json.loads((FX / doc["triple_registration_ledger_fixture"]).read_text())
    dryrun = json.loads((FX / doc["uat_signoff_dryrun_ledger_fixture"]).read_text())
    if triple.get("triple_registration_complete"):
        raise SystemExit("triple_registration_complete must be false")
    if dryrun.get("real_human_signoff_obtained"):
        raise SystemExit("real_human_signoff_obtained must be false")
    if triple.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match triple registration ledger")
    items = doc.get("recheck_items", [])
    if len(items) != int(doc.get("expected_recheck_count", 0)):
        raise SystemExit("recheck_items count mismatch")
    for item in items:
        if item.get("recheck_executed"):
            raise SystemExit(f"{item.get('recheck_id')} recheck_executed must be false")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: triple-reg / signoff dry-run recheck ledger ({len(items)} items)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()