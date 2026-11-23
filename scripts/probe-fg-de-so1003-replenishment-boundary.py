#!/usr/bin/env python3
"""R19 v1.135: in-process probe — SO1003 rejected by replenishment-gap schema (no F/G chat)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ontoexec"))

from app.errors import DeError  # noqa: E402
from app.fg_support import FG_REPLENISHMENT_GAP_V11, validate_service_arguments  # noqa: E402


def main() -> None:
    try:
        validate_service_arguments(
            FG_REPLENISHMENT_GAP_V11,
            {"order_id": "SO1003", "target_quantity": 120},
        )
    except DeError as exc:
        if exc.code != "INVALID_REQUEST":
            raise SystemExit(f"unexpected error code: {exc.code}") from exc
        print("OK: SO1003 rejected at replenishment-gap input_schema (probe)")
        return
    raise SystemExit("SO1003 must be rejected by replenishment-gap")


if __name__ == "__main__":
    main()