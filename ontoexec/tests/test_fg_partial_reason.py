"""PARTIAL responses require a real reason or a known truncation signal."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.errors import DeError
from app.fg_execution_response import project_direct_execution
from app.fg_service_lookup import project_service_payload


DIRECT_BASE = {
    "execution_id": "exe_partial_1",
    "status": "PARTIAL",
    "result": {"rows": [{"id": "1"}], "truncated": True},
    "actual_dependencies": [],
    "evidence_ref": {"execution_id": "exe_partial_1"},
    "error": None,
}
SERVICE_BASE = {
    "status": "PARTIAL",
    "result": {"partial": True},
    "step_executions": [],
    "error": None,
}


class PartialReasonTests(unittest.TestCase):
    def test_direct_truncation_uses_known_reason(self):
        body = project_direct_execution(DIRECT_BASE)
        self.assertEqual(
            body["partial_reason"],
            "Result truncated by execution limit.",
        )

    def test_direct_partial_without_reason_fails_closed(self):
        body = {
            **DIRECT_BASE,
            "result": {"rows": [{"id": "1"}]},
        }
        with self.assertRaises(DeError) as result:
            project_direct_execution(body)
        self.assertEqual(result.exception.code, "REFERENCE_NOT_READY")

    def test_service_partial_without_error_reason_fails_closed(self):
        with self.assertRaises(DeError) as result:
            project_service_payload(
                SERVICE_BASE,
                service_execution_id="svc_partial_1",
                service_ref={"service_id": "svc-1", "version": "1"},
                dependency_snapshot_ref="snapshot-partial-1",
            )
        self.assertEqual(result.exception.code, "REFERENCE_NOT_READY")

    def test_partial_controlled_error_is_preserved_as_reason(self):
        body = project_service_payload(
            {
                **SERVICE_BASE,
                "error": {
                    "code": "EXECUTION_ERROR",
                    "message": "one step failed",
                    "retryable": False,
                },
            },
            service_execution_id="svc_partial_1",
            service_ref={"service_id": "svc-1", "version": "1"},
            dependency_snapshot_ref="snapshot-partial-1",
        )
        self.assertEqual(body["partial_reason"], "one step failed")


if __name__ == "__main__":
    unittest.main()
