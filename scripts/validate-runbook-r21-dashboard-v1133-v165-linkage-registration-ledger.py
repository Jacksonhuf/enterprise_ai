#!/usr/bin/env python3
"""R21 v1.133 dashboard dry-run gate ↔ open-gap dashboard linkage v1.65 baseline registration (v1.134)."""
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
    status = doc.get("ledger_status")
    if status != "R21_DASHBOARD_V1133_V165_LINKAGE_REGISTRATION_V1134":
        raise SystemExit("ledger_status must be R21_DASHBOARD_V1133_V165_LINKAGE_REGISTRATION_V1134")
    if doc.get("same_window_registration_complete"):
        raise SystemExit("same_window_registration_complete must be false in rehearsal")
    for name in doc.get("pilot_docs", []):
        if not (DOC / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
    subprocess.run(
        [
            PY,
            str(
                ROOT / "scripts/validate-runbook-r22-signoff-dashboard-path-dryrun-rehearsal-gate.py"
            ),
            str(FX / doc["signoff_dashboard_path_dryrun_gate_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    baseline = json.loads((FX / doc["open_gap_dashboard_linkage_baseline_fixture"]).read_text())
    if baseline.get("linkage_status") != "R21_OPEN_GAP_DASHBOARD_V165":
        raise SystemExit("baseline must be R21_OPEN_GAP_DASHBOARD_V165")
    current = json.loads((FX / doc["current_dashboard_linkage_fixture"]).read_text())
    if "v1.133" not in doc["current_dashboard_linkage_fixture"]:
        raise SystemExit("current linkage must be v1.133")
    for key in doc.get("shared_baseline_keys", []):
        if baseline.get(key) != current.get(key):
            raise SystemExit(f"shared key {key} must match between v1.65 and v1.133 linkage")
    gate = json.loads((FX / doc["signoff_dashboard_path_dryrun_gate_fixture"]).read_text())
    if gate.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.133 dashboard dry-run gate")
    items = doc.get("registration_items", [])
    if len(items) != int(doc.get("expected_registration_count", 0)):
        raise SystemExit("registration_items count mismatch")
    for item in items:
        if not item.get("registration_documented"):
            raise SystemExit(f"{item.get('registration_id')} must be documented")
        if item.get("registration_executed"):
            raise SystemExit(f"{item.get('registration_id')} registration_executed must be false")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: v1133/v165 dashboard linkage registration ledger ({len(items)} items)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()