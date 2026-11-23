#!/usr/bin/env python3
"""Gate: v1.131 triple-reg dry-run recheck with v1.130 triple rehearsal gate."""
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
    if doc.get("gate_status") != "R22_TRIPLE_REG_SIGNOFF_DRYRUN_REHEARSAL_GATE_V1131":
        raise SystemExit(
            "gate_status must be R22_TRIPLE_REG_SIGNOFF_DRYRUN_REHEARSAL_GATE_V1131"
        )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r22-triple-reg-signoff-dryrun-recheck-ledger.py"),
            str(FX / doc["triple_reg_signoff_dryrun_recheck_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-r22-uat-slo-formal-pending-triple-rehearsal-gate.py"),
            str(FX / doc["triple_rehearsal_gate_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    parent = json.loads((FX / doc["triple_rehearsal_gate_fixture"]).read_text())
    if parent.get("release_window_id") != doc.get("release_window_id"):
        raise SystemExit("release_window_id must match v1.130 triple rehearsal gate")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: triple-reg / signoff dry-run rehearsal gate (mock)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()