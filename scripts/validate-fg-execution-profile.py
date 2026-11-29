#!/usr/bin/env python3
"""Freeze the reviewed difference between ExecutionRequest and D/E compatibility."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ontoexec"))

from app.fg_support import EXECUTION_REQUEST_COMPAT  # noqa: E402

SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
FORMAL = {
    "capability_type": "BASIC_RULE",
    "target": {"asset_id": "chip-gap-metric"},
    "payload": {
        "inputs": {"order_id": "SO1002", "target_quantity": 350},
    },
    "preconditions": {"context_receipt": "ctx-execution-profile"},
    "execution_options": {"max_rows": 100},
    "correlation_context": {
        "turn_id": "turn-profile",
        "application_release_id": "release-profile",
        "assistant_message_id": "message-profile",
        "tool_call_id": "tool-profile",
    },
}
COMPAT = {
    "capability_type": "BASIC_RULE",
    "asset_ref": {"asset_id": "chip-gap-metric"},
    "payload": {
        "rule_ref": "rule.fg.so1002_replenishment",
        "inputs": {"order_id": "SO1002", "target_quantity": 350},
    },
}


def _formal_validator() -> Draft202012Validator:
    uri = "urn:cognara:fg-ae:v0.3"
    resource_spec = copy.deepcopy(SPEC)
    resource_spec["$id"] = uri
    registry = Registry().with_resource(
        uri,
        Resource.from_contents(resource_spec, default_specification=DRAFT202012),
    )
    return Draft202012Validator(
        {"$ref": uri + "#/components/schemas/ExecutionRequest"},
        registry=registry,
    )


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
    compat_errors = _errors(formal, COMPAT)
    if not compat_errors:
        raise SystemExit(
            "Compatibility payload unexpectedly satisfies the formal contract; "
            "review and remove the documented exception"
        )
    if not EXECUTION_REQUEST_COMPAT.is_valid(COMPAT):
        raise SystemExit("D/E compatibility profile rejects its documented Go-compatible payload")
    formal_under_compat = _errors(EXECUTION_REQUEST_COMPAT, FORMAL)
    if "required:payload" not in formal_under_compat:
        raise SystemExit(
            "D/E compatibility profile unexpectedly accepts the formal rule payload; "
            "review and remove the rule_ref exception"
        )

    normalized = copy.deepcopy(COMPAT)
    normalized["target"] = normalized.pop("asset_ref")
    normalized["payload"].pop("rule_ref")
    normalized["preconditions"] = {"context_receipt": "ctx-execution-profile"}
    normalized["correlation_context"] = copy.deepcopy(FORMAL["correlation_context"])
    if not formal.is_valid(normalized):
        raise SystemExit(
            "Known compatibility transformations no longer produce a formal ExecutionRequest"
        )


def main() -> int:
    validate_profiles()
    print(
        "OK: ExecutionRequest profile drift gate "
        "(formal V0.3 + reviewed rule_ref/asset_ref/required-context exception)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
