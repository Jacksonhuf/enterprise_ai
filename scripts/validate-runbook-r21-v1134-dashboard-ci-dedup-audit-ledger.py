#!/usr/bin/env python3
"""Audit: V1134 chain vs fg-validation dashboard linkage dedup (v1.135)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT / "docs/development/fixtures"


def main() -> None:
    path = Path(sys.argv[1])
    doc = json.loads(path.read_text())
    if doc.get("ledger_status") != "R21_DASHBOARD_V1134_CI_DEDUP_AUDIT_V1135":
        raise SystemExit("ledger_status must be R21_DASHBOARD_V1134_CI_DEDUP_AUDIT_V1135")
    if doc.get("ci_dedup_audit_passed"):
        raise SystemExit("ci_dedup_audit_passed must be false in rehearsal")
    rules = doc.get("ci_dedup_rules", {})
    forbidden = rules.get("forbidden_chain_step_script", "")
    chain = json.loads((FX / doc["rehearsal_chain_fixture"]).read_text())
    if chain.get("chain_status") not in (
        "RUNBOOK_REHEARSAL_CHAIN_V1135",
        "RUNBOOK_REHEARSAL_CHAIN_V1136",
        "RUNBOOK_REHEARSAL_CHAIN_V1137",
        "RUNBOOK_REHEARSAL_CHAIN_V1138",
        "RUNBOOK_REHEARSAL_CHAIN_V1139",
    ):
        raise SystemExit("audit chain must be V1135–V1139")
    for step in chain.get("steps", []):
        if step.get("script") == forbidden:
            raise SystemExit("dashboard linkage must not appear as chain step")
    main_script = rules.get("main_table8_step_script", "")
    count = sum(1 for s in chain.get("steps", []) if s.get("script") == main_script)
    expected = int(rules.get("expected_main_table8_step_count", 0))
    if count != expected:
        raise SystemExit(f"expected {expected} main-table8 steps, got {count}")
    wf_path = ROOT / doc["workflow_fixture"]
    if not wf_path.is_file():
        raise SystemExit("missing workflow fixture")
    wf_text = wf_path.read_text(encoding="utf-8")
    skip_env = rules.get("dashboard_step_skip_env_var", "")
    if skip_env not in wf_text:
        raise SystemExit("workflow must document dashboard skip env")
    if forbidden not in wf_text:
        raise SystemExit("workflow must still run dashboard linkage step")
    linkage = json.loads((FX / doc["dashboard_linkage_fixture"]).read_text())
    baseline = json.loads((FX / doc["baseline_linkage_fixture"]).read_text())
    key = "main_table8_signoff_dashboard_path_fixture"
    if linkage.get(key) != baseline.get(key):
        raise SystemExit("v1.135 linkage must keep v1.65 main_table8 path fixture")
    if linkage.get("rehearsal_chain_fixture") != doc["rehearsal_chain_fixture"]:
        raise SystemExit("linkage chain ref must match audit chain")
    items = doc.get("audit_items", [])
    if len(items) != int(doc.get("expected_audit_count", 0)):
        raise SystemExit("audit_items count mismatch")
    for item in items:
        if not item.get("audit_documented"):
            raise SystemExit(f"{item.get('audit_id')} must be documented")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print(f"OK: V1134 dashboard CI dedup audit ({len(items)} checks)")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()