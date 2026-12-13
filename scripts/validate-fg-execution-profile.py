#!/usr/bin/env python3
"""Validate the single formal ExecutionRequest profile used by F/G and D/E."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ontoexec"))

from app.fg_contract_validation import contract_validator  # noqa: E402
from app.fg_support import EXECUTION_REQUEST_COMPAT  # noqa: E402

SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
FORMAL = {
    "capability_type": "BASIC_RULE",
    "target": {"asset_id": "chip-gap-metric"},
    "payload": {
        "inputs": {"order_id": "SO1002", "target_quantity": 350},
    },
    "execution_options": {"max_rows": 100},
    "principal_context": {
        "tenant_id": "42",
        "actor_user_id": "demo-user",
        "application_id": "channel-replenishment",
        "application_release_id": "release-profile",
        "turn_id": "turn-profile",
        "purpose": "application_turn",
    },
    "correlation_context": {
        "turn_id": "turn-profile",
        "application_release_id": "release-profile",
        "assistant_message_id": "message-profile",
        "tool_call_id": "tool-profile",
    },
}
def _formal_validator():
    return contract_validator(SPEC, "ExecutionRequest")


def _errors(validator, value) -> set[str]:
    return {
        f"{error.validator}:{'.'.join(str(part) for part in error.absolute_path)}"
        for error in validator.iter_errors(value)
    }


def validate_profiles() -> None:
    formal = _formal_validator()
    formal_errors = _errors(formal, FORMAL)
    if formal_errors:
        raise SystemExit(
            "Formal ExecutionRequest fixture no longer matches the frozen contract: "
            + ", ".join(sorted(formal_errors))
        )
    if not EXECUTION_REQUEST_COMPAT.is_valid(FORMAL):
        raise SystemExit(
            "D/E execution validator rejects the formal ExecutionRequest profile"
        )


def main() -> int:
    validate_profiles()
    print(
        "OK: formal ExecutionRequest profile"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
