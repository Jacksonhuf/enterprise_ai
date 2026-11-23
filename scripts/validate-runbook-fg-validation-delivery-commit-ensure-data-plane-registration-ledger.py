#!/usr/bin/env python3
"""Register delivery-commit publish via ensure_data_plane (v1.139)."""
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
    if doc.get("ledger_status") != "RUNBOOK_FG_VALIDATION_DELIVERY_COMMIT_ENSURE_DATA_PLANE_V1139":
        raise SystemExit("ledger_status mismatch")
    if doc.get("registration_complete"):
        raise SystemExit("registration_complete must be false in rehearsal")
    mod = ROOT / doc["fg_support_module"]
    src = mod.read_text(encoding="utf-8")
    fn = doc["ensure_function"]
    if f"def {fn}" not in src:
        raise SystemExit(f"{mod} must define {fn}")
    if f"{fn}()" not in src.split("def ensure_data_plane")[1].split("def ", 1)[0]:
        raise SystemExit("ensure_data_plane must call ensure_delivery_commit_published")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-runbook-fg-validation-ci-billing-empty-run-linkage-ledger.py"),
            str(FX / doc["prior_billing_linkage_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-fg-de-integrated-so1003-delivery-commit-service-execution-probe.py"),
            str(FX / doc["service_execution_probe_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    chain = json.loads((FX / doc["rehearsal_chain_fixture"]).read_text())
    if chain.get("chain_status") != "RUNBOOK_REHEARSAL_CHAIN_V1139":
        raise SystemExit("chain must be V1139")
    expected = int(doc.get("registered_chain_step_count", 0))
    if len(chain.get("steps", [])) != expected:
        raise SystemExit(f"chain steps must be {expected}")
    if not doc.get("production_apply_forbidden"):
        raise SystemExit("production_apply_forbidden must be true")
    print("OK: delivery-commit ensure_data_plane registration")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()