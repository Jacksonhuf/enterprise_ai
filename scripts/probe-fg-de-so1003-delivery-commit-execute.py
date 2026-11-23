#!/usr/bin/env python3
"""R19 v1.137: in-process execute — SO1003 via bootstrap data plane (e.invoke)."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ontoexec"))

DATA = ROOT / "ontoexec" / "data" / "platform.db"
if not DATA.is_file():
    raise SystemExit("ontoexec/data/platform.db required for delivery-commit execute probe")


def main() -> None:
    os.environ.setdefault("DE_FG_DOWNSTREAM", "integrated")
    os.environ.setdefault("DE_DATA_DIR", str(ROOT / "ontoexec" / "data"))
    from app import bootstrap, e  # noqa: E402

    bootstrap.ensure()
    direct = e.invoke(
        "svc.delivery.commit-check",
        "1.0.0",
        {"order_id": "SO1003", "plant_id": "PLANT1"},
        principal={"user_id": "u_manager", "roles": ["manager"]},
    )
    if direct.get("status") != "SUCCESS":
        raise SystemExit(f"e.invoke failed: {direct}")
    data = direct.get("data") or {}
    if data.get("can_commit") is not True:
        raise SystemExit(f"SC-012 integrated SO1003 expected can_commit true, got {data!r}")
    print("OK: SO1003 delivery-commit executed (integrated bootstrap)")
    print(f"  can_commit={data.get('can_commit')} earliest={data.get('earliest')}")


if __name__ == "__main__":
    main()