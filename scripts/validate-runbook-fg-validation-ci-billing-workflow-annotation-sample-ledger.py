#!/usr/bin/env python3
"""Register workflow comment sample for billing empty runs (v1.139)."""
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
    if doc.get("ledger_status") != "RUNBOOK_FG_VALIDATION_CI_BILLING_WORKFLOW_ANNOTATION_V1139":
        raise SystemExit("ledger_status mismatch")
    if doc.get("annotation_registration_complete"):
        raise SystemExit("annotation_registration_complete must be false")
    marker = doc.get("required_workflow_comment_marker", "")
    wf = (ROOT / doc["workflow_fixture"]).read_text(encoding="utf-8")
    if marker not in wf:
        raise SystemExit(f"workflow must contain comment marker: {marker}")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-ci-billing-empty-run-linkage-ledger.py"),
            str(FX / doc["prior_billing_linkage_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    chain = json.loads((FX / doc["rehearsal_chain_fixture"]).read_text())
    if len(chain.get("steps", [])) != int(doc.get("registered_chain_step_count", 0)):
        raise SystemExit("chain step count mismatch")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: billing workflow annotation sample registered")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()