#!/usr/bin/env python3
"""Register fg-validation CI duration tiers (v1.137)."""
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
    if doc.get("ledger_status") != "RUNBOOK_FG_VALIDATION_CHAIN_DURATION_TIER_REGISTRATION_V1137":
        raise SystemExit("ledger_status must be RUNBOOK_FG_VALIDATION_CHAIN_DURATION_TIER_REGISTRATION_V1137")
    if doc.get("duration_registration_complete"):
        raise SystemExit("duration_registration_complete must be false in rehearsal")
    tiers = doc.get("duration_tiers_ci_mock", {})
    if tiers.get("tier_warn_max_seconds", 0) <= tiers.get("tier_ok_max_seconds", 0):
        raise SystemExit("warn tier must exceed ok tier")
    if tiers.get("tier_fail_min_seconds", 0) < tiers.get("tier_warn_max_seconds", 0):
        raise SystemExit("fail tier must be >= warn tier")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-chain-budget-registration-ledger.py"),
            str(FX / doc["prior_chain_budget_ledger_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    chain = json.loads((FX / doc["rehearsal_chain_fixture"]).read_text())
    if chain.get("chain_status") != "RUNBOOK_REHEARSAL_CHAIN_V1137":
        raise SystemExit("duration tier chain must be V1137")
    expected = int(doc.get("registered_chain_step_count", 0))
    tol = int(doc.get("step_count_tolerance", 0))
    steps = chain.get("steps", [])
    if abs(len(steps) - expected) > tol:
        raise SystemExit(f"chain step count {len(steps)} != registered {expected}±{tol}")
    wf = (ROOT / doc["workflow_fixture"]).read_text(encoding="utf-8")
    if doc["rehearsal_chain_fixture"] not in wf:
        if "runbook-rehearsal-chain-orchestration-v1." not in wf:
            raise SystemExit("workflow must reference a chain orchestration fixture")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: fg-validation duration tiers registered ({len(steps)} steps)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()