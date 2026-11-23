#!/usr/bin/env python3
"""R22 v1.132 signoff-path gate ↔ main-table #8 dashboard path same-window recheck (v1.133)."""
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
    if doc.get("ledger_status") != "R22_SIGNOFF_DASHBOARD_PATH_DRYRUN_RECHECK_V1133":
        raise SystemExit("ledger_status must be R22_SIGNOFF_DASHBOARD_PATH_DRYRUN_RECHECK_V1133")
    if doc.get("joint_recheck_passed"):
        raise SystemExit("joint_recheck_passed must be false in rehearsal")
    for name in doc.get("pilot_docs", []):
        if not (DOC / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r22-triple-dryrun-signoff-path-rehearsal-gate.py"),
            str(FX / doc["signoff_path_joint_gate_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-main-table8-signoff-dashboard-path.py"),
            str(FX / doc["main_table8_signoff_dashboard_path_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    gate = json.loads((FX / doc["signoff_path_joint_gate_fixture"]).read_text())
    dash = json.loads((FX / doc["main_table8_signoff_dashboard_path_fixture"]).read_text())
    if gate.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match signoff-path gate")
    if not dash.get("production_signoff_still_placeholder"):
        raise SystemExit("dashboard path must keep placeholder signoff")
    items = doc.get("recheck_items", [])
    if len(items) != int(doc.get("expected_recheck_count", 0)):
        raise SystemExit("recheck_items count mismatch")
    for item in items:
        if item.get("recheck_executed"):
            raise SystemExit(f"{item.get('recheck_id')} recheck_executed must be false")
        if item.get("joint_recheck_passed_allowed"):
            raise SystemExit("joint_recheck_passed_allowed must not be true")
        if item.get("production_signoff_allowed"):
            raise SystemExit("production_signoff_allowed must not be true")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: signoff-path / dashboard-path dry-run recheck ledger ({len(items)} items)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()