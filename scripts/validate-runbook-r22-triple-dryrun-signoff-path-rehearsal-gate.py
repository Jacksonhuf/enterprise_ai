#!/usr/bin/env python3
"""Gate: v1.132 signoff-path joint with v1.131 triple/dry-run gate."""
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
    if doc.get("gate_status") != "R22_TRIPLE_DRYRUN_SIGNOFF_PATH_REHEARSAL_GATE_V1132":
        raise SystemExit(
            "gate_status must be R22_TRIPLE_DRYRUN_SIGNOFF_PATH_REHEARSAL_GATE_V1132"
        )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r22-triple-dryrun-signoff-path-joint-ledger.py"),
            str(FX / doc["signoff_path_joint_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    parent = json.loads((FX / doc["triple_reg_signoff_dryrun_gate_fixture"]).read_text())
    if parent.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.131 gate")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: triple/dry-run signoff-path rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()