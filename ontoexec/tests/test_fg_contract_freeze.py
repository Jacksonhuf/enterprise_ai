"""R11 freezes the implemented operation surface and reviewed extensions."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/validate-fg-contract-freeze.py"
SPEC = importlib.util.spec_from_file_location("fg_contract_freeze", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
freeze_gate = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = freeze_gate
SPEC.loader.exec_module(freeze_gate)


def _documents():
    formal = json.loads(freeze_gate.FORMAL.read_text(encoding="utf-8"))
    freeze = json.loads(freeze_gate.FREEZE.read_text(encoding="utf-8"))
    routes = freeze_gate.de_routes(freeze_gate.DE_ROUTES)
    return formal, freeze, routes


def test_runtime_compatibility_freeze_is_current():
    formal, freeze, routes = _documents()
    assert freeze_gate.validate(formal, freeze, routes) == []


def test_contract_hash_drift_requires_review():
    formal, freeze, routes = _documents()
    changed = copy.deepcopy(formal)
    changed["info"]["description"] += " changed"
    errors = freeze_gate.validate(changed, freeze, routes)
    assert any("canonical hash changed" in error for error in errors)


def test_provider_route_ownership_and_fgx06_open_item_are_frozen():
    formal, freeze, routes = _documents()
    changed = copy.deepcopy(freeze)
    identity = next(
        item for item in changed["operations"] if item["id"] == "FGX_01"
    )
    identity["provider"] = "DE_PYTHON"
    execution = next(
        item for item in changed["operations"] if item["id"] == "FGX_06"
    )
    execution.pop("request_profile")
    errors = freeze_gate.validate(formal, changed, routes)
    assert any("D/E route is missing" in error for error in errors)
    assert any("must retain the reviewed OPEN" in error for error in errors)


def test_every_formal_operation_must_be_registered():
    formal, freeze, routes = _documents()
    changed = copy.deepcopy(freeze)
    changed["operations"] = [
        item for item in changed["operations"] if item["id"] != "FGX_09"
    ]
    errors = freeze_gate.validate(formal, changed, routes)
    assert any("FGX_09" in error for error in errors)


def test_async_task_schemas_accept_frozen_examples_and_reject_drift():
    schema_doc = json.loads(
        (
            ROOT / "ontoexec/contracts/fg_async_tasks_v1.schema.json"
        ).read_text(encoding="utf-8")
    )
    submit = {
        "operation": "SERVICE_EXECUTION",
        "service_ref": {
            "service_id": "replenishment-gap",
            "version": "v1.1",
        },
        "channel": "INTERNAL_APPLICATION",
        "arguments": {"order_id": "SO1002", "target_quantity": 350},
        "correlation_context": {
            "turn_id": "turn-1",
            "application_release_id": "release-1",
            "assistant_message_id": "message-1",
            "tool_call_id": "tool-1",
        },
    }
    task = {
        "task_id": "atask_" + "a" * 24,
        "operation": "SERVICE_EXECUTION",
        "state": "PENDING",
        "recommended_poll_interval_ms": 200,
        "service_execution_id": "svc_exec_1",
        "created_at": "2026-12-01T12:00:00.000Z",
        "updated_at": "2026-12-01T12:00:00.000Z",
    }
    cancel = {
        "task_id": "atask_" + "a" * 24,
        "status": "CANCEL_ACCEPTED",
        "downstream_abort_signaled": True,
        "message": "accepted",
    }
    submit_validator = Draft202012Validator(
        {"$ref": "#/$defs/SubmitRequest", "$defs": schema_doc["$defs"]}
    )
    task_validator = Draft202012Validator(
        {"$ref": "#/$defs/TaskView", "$defs": schema_doc["$defs"]}
    )
    cancel_validator = Draft202012Validator(
        {"$ref": "#/$defs/CancelResponse", "$defs": schema_doc["$defs"]}
    )
    assert not list(submit_validator.iter_errors(submit))
    assert not list(task_validator.iter_errors(task))
    assert not list(cancel_validator.iter_errors(cancel))

    unknown = copy.deepcopy(submit)
    unknown["owner"] = {"tenant_id": "attacker"}
    assert list(submit_validator.iter_errors(unknown))

    wrong_operation = copy.deepcopy(submit)
    wrong_operation["operation"] = "DIRECT_EXECUTION"
    assert list(submit_validator.iter_errors(wrong_operation))

    missing_state = copy.deepcopy(task)
    missing_state.pop("state")
    assert list(task_validator.iter_errors(missing_state))

    wrong_cancel = copy.deepcopy(cancel)
    wrong_cancel["status"] = "STOPPED"
    assert list(cancel_validator.iter_errors(wrong_cancel))


def test_extension_schema_reference_cannot_escape_repository():
    formal, freeze, routes = _documents()
    changed = copy.deepcopy(freeze)
    extension = next(
        item
        for item in changed["operations"]
        if item["id"] == "FGX_EXT_ASYNC_SUBMIT"
    )
    extension["request_schema_ref"] = "../outside.json#/$defs/Request"
    errors = freeze_gate.validate(formal, changed, routes)
    assert any("extension schema escapes repository" in error for error in errors)


def test_freeze_gate_cli_passes():
    assert freeze_gate.main() == 0
