#!/usr/bin/env python3
"""Link fg-validation CI billing empty-run to duration tiers (v1.138)."""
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
    if doc.get("ledger_status") != "RUNBOOK_FG_VALIDATION_CI_BILLING_EMPTY_RUN_LINKAGE_V1138":
        raise SystemExit("ledger_status must be RUNBOOK_FG_VALIDATION_CI_BILLING_EMPTY_RUN_LINKAGE_V1138")
    if doc.get("linkage_registration_complete"):
        raise SystemExit("linkage_registration_complete must be false in rehearsal")
    prior = json.loads((FX / doc["prior_duration_tier_ledger_fixture"]).read_text())
    tiers = prior.get("duration_tiers_ci_mock", {})
    signals = doc.get("billing_empty_run_signals", {})
    if signals.get("pairs_with_duration_tier_empty_steps_flag"):
        if not tiers.get("empty_steps_failure_is_billing_not_code"):
            raise SystemExit("duration tier must declare empty_steps_failure_is_billing_not_code")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-chain-duration-tier-registration-ledger.py"),
            str(FX / doc["prior_duration_tier_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    chain = json.loads((FX / doc["rehearsal_chain_fixture"]).read_text())
    if chain.get("chain_status") != "RUNBOOK_REHEARSAL_CHAIN_V1138":
        raise SystemExit("billing linkage chain must be V1138")
    expected = int(doc.get("registered_chain_step_count", 0))
    if abs(len(chain.get("steps", [])) - expected) > int(doc.get("step_count_tolerance", 0)):
        raise SystemExit(f"chain steps != registered {expected}")
    wf = (ROOT / doc["workflow_fixture"]).read_text(encoding="utf-8")
    if doc["rehearsal_chain_fixture"] not in wf:
        if "runbook-rehearsal-chain-orchestration-v1." not in wf:
            raise SystemExit("workflow must reference chain orchestration fixture")
    if signals.get("annotation_empty_steps_is_billing") and "billing note" not in wf:
        raise SystemExit("workflow should document billing empty-run (v1.139+)")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: fg-validation billing empty-run linkage registered")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()