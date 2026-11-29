"""Successful E output is validated against the immutable service contract."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import e, store
from app.errors import DeError


DEFINITION = {
    "service_id": "svc.test.output",
    "version": "1.0.0",
    "kind": "SCENARIO",
    "purpose": "output contract fixture",
    "input_schema": {"type": "object"},
    "output_schema": {
        "type": "object",
        "required": ["q"],
        "properties": {"q": {"type": "string"}},
        "additionalProperties": False,
    },
    "dependencies": {"assets": ["asset-1"], "capabilities": ["BASIC_RULE"]},
    "steps": [
        {
            "id": "step",
            "type": "D_CALL",
            "capability_type": "BASIC_RULE",
            "target_asset": "asset-1",
            "payload": {"rule_ref": "rule.fixture", "inputs": {}},
            "output_as": "step",
        }
    ],
    "output_mapping": {"q": "$step.value"},
    "constraints": {"max_steps": 2, "timeout_ms": 5000, "fail_policy": "FAIL_FAST"},
}


class ServiceOutputSchemaTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "platform.db"
        self.store = patch.object(store, "PLATFORM_DB", self.database)
        self.store.start()
        store.init()
        store.save_service(DEFINITION, "2026-11-29T00:00:00Z")
        store.set_service_status("svc.test.output", "1.0.0", "PUBLISHED")

    def tearDown(self):
        self.store.stop()
        self.temporary.cleanup()

    def test_mismatched_success_output_is_execution_error_without_echo(self):
        downstream = {
            "execution_id": "exe-output-invalid",
            "status": "SUCCESS",
            "data": {"value": 123},
            "evidence_ref": "evd-output-invalid",
        }
        with patch("app.e.d.handle", return_value=(downstream, 200)):
            with self.assertRaises(DeError) as result:
                e.invoke(
                    "svc.test.output",
                    "1.0.0",
                    {},
                    principal={"user_id": "u1"},
                    correlation={"request_id": "request-output-invalid"},
                )
        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.detail["path"], "q")
        self.assertNotIn("123", str(result.exception.to_dict()))
        self.assertNotIn("string", str(result.exception.to_dict()))

    def test_matching_success_output_passes(self):
        downstream = {
            "execution_id": "exe-output-valid",
            "status": "SUCCESS",
            "data": {"value": "123"},
            "evidence_ref": "evd-output-valid",
        }
        with patch("app.e.d.handle", return_value=(downstream, 200)):
            result = e.invoke(
                "svc.test.output",
                "1.0.0",
                {},
                principal={"user_id": "u1"},
                correlation={"request_id": "request-output-valid"},
            )
        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["data"], {"q": "123"})

    def test_invalid_input_or_output_schema_is_rejected_before_store(self):
        cases = (
            (
                "svc.test.invalid-input",
                {
                    **DEFINITION,
                    "service_id": "svc.test.invalid-input",
                    "input_schema": {"type": "not-a-json-schema-type"},
                },
            ),
            (
                "svc.test.invalid-output",
                {
                    **DEFINITION,
                    "service_id": "svc.test.invalid-output",
                    "output_schema": {"required": "not-an-array"},
                },
            ),
        )
        for service_id, definition in cases:
            with self.subTest(service_id=service_id), self.assertRaises(
                DeError
            ) as result:
                e.define(definition)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")
            self.assertIsNone(store.get_service(service_id, "1.0.0"))


if __name__ == "__main__":
    unittest.main()
