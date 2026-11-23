#!/usr/bin/env python3
"""Register fg-validation rehearsal chain step budget (v1.136)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "docs/development/fixtures"


def main() -> None:
    path = Path(sys.argv[1])
    doc = json.loads(path.read_text())
    if doc.get("ledger_status") != "RUNBOOK_FG_VALIDATION_CHAIN_BUDGET_REGISTRATION_V1136":
        raise SystemExit("ledger_status must be RUNBOOK_FG_VALIDATION_CHAIN_BUDGET_REGISTRATION_V1136")
    if doc.get("budget_registration_complete"):
        raise SystemExit("budget_registration_complete must be false in rehearsal")
    budget = doc.get("registered_budget", {})
    chain = json.loads((FX / doc["rehearsal_chain_fixture"]).read_text())
    if chain.get("chain_status") != "RUNBOOK_REHEARSAL_CHAIN_V1136":
        raise SystemExit("budget chain must be V1136")
    steps = chain.get("steps", [])
    expected = int(budget.get("chain_step_count", 0))
    tol = int(budget.get("step_count_tolerance", 0))
    if abs(len(steps) - expected) > tol:
        raise SystemExit(f"chain step count {len(steps)} != budget {expected}±{tol}")
    for script in budget.get("nested_gate_steps_marked_heavy", []):
        if not any(s.get("script") == script for s in steps):
            raise SystemExit(f"heavy step must remain in chain: {script}")
    wf = (ROOT / doc["workflow_fixture"]).read_text(encoding="utf-8")
    if budget.get("workflow_run_chain_step") and "validate-runbook-rehearsal-chain-orchestration.py" not in wf:
        raise SystemExit("workflow must run chain orchestration")
    skip = budget.get("dashboard_skip_env_var", "")
    if skip and skip not in wf:
        raise SystemExit("workflow must document dashboard skip env")
    if doc["rehearsal_chain_fixture"] not in wf:
        if "validate-runbook-rehearsal-chain-orchestration.py" not in wf:
            raise SystemExit("workflow must run chain orchestration")
        if "runbook-rehearsal-chain-orchestration-v1." not in wf:
            raise SystemExit("workflow must reference a v1 chain orchestration fixture")
    dedup = json.loads((FX / doc["dashboard_dedup_audit_fixture"]).read_text())
    if dedup.get("rehearsal_chain_fixture") != doc["rehearsal_chain_fixture"]:
        raise SystemExit("dedup audit must reference same chain fixture")
    for name in doc.get("pilot_docs", []):
        if not (ROOT / "docs/development" / name).is_file():
            raise SystemExit(f"missing pilot doc {name}")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: fg-validation chain budget registered ({len(steps)} steps)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()