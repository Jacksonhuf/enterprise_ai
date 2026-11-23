#!/usr/bin/env python3
"""Validate SO1003 delivery-commit service-executions probe."""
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
    if doc.get("probe_status") != "FG_DE_INTEGRATED_SO1003_DELIVERY_COMMIT_SVC_EXEC_PROBE_V138":
        raise SystemExit("probe_status must be FG_DE_INTEGRATED_SO1003_DELIVERY_COMMIT_SVC_EXEC_PROBE_V138")
    db = ROOT / doc.get("requires_platform_db", "")
    if not db.is_file():
        raise SystemExit(f"missing data plane: {db}")
    subprocess.run(
        [
            PY,
            str(ROOT / "scripts/validate-fg-de-integrated-so1003-delivery-commit-execute-probe.py"),
            str(FX / doc["execute_probe_fixture"]),
        ],
        check=True,
        cwd=ROOT,
    )
    subprocess.run([PY, str(ROOT / doc["probe_script"])], check=True, cwd=ROOT)
    print("OK: SO1003 delivery-commit service-executions probe fixture")
    print(f"Validated {path}")


if __name__ == "__main__":
    main()