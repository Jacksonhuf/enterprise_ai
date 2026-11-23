#!/usr/bin/env python3
"""Joint ledger: v1.131 triple/dry-run gate + main-table signoff path (v1.132)."""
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
    if doc.get("ledger_status") != "R22_TRIPLE_DRYRUN_SIGNOFF_PATH_JOINT_V1132":
        raise SystemExit("ledger_status must be R22_TRIPLE_DRYRUN_SIGNOFF_PATH_JOINT_V1132")
    if doc.get("signoff_path_dryrun_joint_complete"):
        raise SystemExit("signoff_path_dryrun_joint_complete must be false in rehearsal")
    for name in doc.get("pilot_docs", []):
        if not (DOC / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r22-triple-reg-signoff-dryrun-rehearsal-gate.py"),
            str(FX / doc["triple_reg_signoff_dryrun_gate_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-main-table-signoff-path-rehearsal.py"),
            str(FX / doc["main_table_signoff_path_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    path_doc = json.loads((FX / doc["main_table_signoff_path_fixture"]).read_text())
    row_by_num = {r.get("row"): r for r in path_doc.get("main_table_rows", [])}
    row6 = row_by_num.get("6", {})
    if "slo" not in str(row6.get("production_gate", "")).lower():
        raise SystemExit("signoff path row 6 must gate on r21_slo_signoff")
    if row6.get("rehearsal_checked"):
        raise SystemExit("row 6 rehearsal_checked must be false")
    row8 = row_by_num.get("8", {})
    if not row8.get("rehearsal_only"):
        raise SystemExit("row 8 must stay rehearsal_only")
    joints = doc.get("joint_rows", [])
    if len(joints) != int(doc.get("expected_joint_count", 0)):
        raise SystemExit("joint_rows count mismatch")
    for joint in joints:
        if not joint.get("joint_documented"):
            raise SystemExit(f"{joint.get('joint_id')} must be documented")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: triple/dry-run signoff-path joint ledger ({len(joints)} rows)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()