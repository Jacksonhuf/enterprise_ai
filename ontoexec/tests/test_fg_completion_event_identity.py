"""R13 completion events bind to the caller's stable service execution ID."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_events, fg_idempotency
from app.fg_contract_validation import contract_validator
from app.fg_idempotency import service_execution_id_for
from app.fg_service_invoke import execute_service_execution
from app.fg_support import FG_REPLENISHMENT_GAP_V11

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads(
    (ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8")
)


class CompletionEventIdentityTests(unittest.TestCase):
    def test_service_event_without_d_execution_uses_stable_service_identity(self):
        audit, usage = fg_events.service_completion_events(
            {
                "tenant_id": "42",
                "actor_user_id": "u1",
                "application_id": "app1",
            },
            "replenishment-gap",
            "svc-no-d-execution",
            None,
            status="FAILED",
        )
        self.assertEqual(audit["event_id"], "audit-svc-no-d-execution")
        self.assertEqual(usage["event_id"], "usage-svc-no-d-execution")
        self.assertEqual(
            audit["correlation"],
            {"service_execution_id": "svc-no-d-execution"},
        )
        self.assertNotIn("evidence_ref", audit)
        self.assertNotIn("execution_id", usage)
        for schema_name, event in (
            ("AuditEvent", audit),
            ("UsageEvent", usage),
        ):
            errors = list(
                contract_validator(SPEC, schema_name).iter_errors(event)
            )
            self.assertEqual(errors, [], [error.message for error in errors])

    def test_completion_event_identity_inputs_fail_closed(self):
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        cases = (
            (principal, "", "svc-1", "exe-1"),
            (principal, "service", "", "exe-1"),
            ({**principal, "tenant_id": "0"}, "service", "svc-1", "exe-1"),
            ({**principal, "actor_user_id": ""}, "service", "svc-1", "exe-1"),
            ({**principal, "application_id": " "}, "service", "svc-1", "exe-1"),
        )
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                fg_events.service_completion_events(
                    args[0],
                    args[1],
                    args[2],
                    args[3],
                )

    def test_service_execution_passes_stable_identity_to_completion_events(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        body = {
            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
            "arguments": {"order_id": "SO1002", "target_quantity": 350},
        }
        expected = service_execution_id_for(auth.principal, "stable-key")
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ), patch(
            "app.fg_service_invoke.e.detail",
            return_value=FG_REPLENISHMENT_GAP_V11,
        ), patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "status": "PUBLISHED",
            }],
        ), patch(
            "app.fg_service_invoke.e.invoke",
            return_value={
                "status": "SUCCESS",
                "data": {"summary": "ok"},
                "steps": [
                    {
                        "id": "stable-step",
                        "execution_id": "exe-stable-1",
                        "status": "SUCCESS",
                    }
                ],
                "evidence_refs": ["evd-stable-1"],
                "execution_ids": ["exe-stable-1"],
            },
        ), patch(
            "app.fg_events.deliver_staged_completion_events"
        ) as deliver:
            result = execute_service_execution(auth, "stable-key", body)
        self.assertEqual(result["status"], "SUCCESS")
        deliver.assert_called_once()
        batch = deliver.call_args.args[0]
        self.assertEqual(
            [(kind, event["event_id"]) for kind, event in batch],
            [
                ("audit-events", "audit-" + expected),
                ("usage-events", "usage-" + expected),
            ],
        )
        self.assertEqual(
            batch[0][1]["correlation"]["service_execution_id"],
            expected,
        )

    def test_service_partial_stages_partial_outcome_with_stable_identity(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        body = {
            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
            "arguments": {"order_id": "SO1002", "target_quantity": 350},
        }
        expected = service_execution_id_for(auth.principal, "partial-key")
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ), patch(
            "app.fg_service_invoke.e.detail",
            return_value=FG_REPLENISHMENT_GAP_V11,
        ), patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "status": "PUBLISHED",
            }],
        ), patch(
            "app.fg_service_invoke.e.invoke",
            return_value={
                "status": "PARTIAL",
                "data": {"summary": "partial"},
                "steps": [
                    {
                        "id": "partial-step",
                        "execution_id": "exe-partial-1",
                        "status": "PARTIAL",
                    }
                ],
                "error": {
                    "code": "EXECUTION_TIMEOUT",
                    "message": "step two timed out",
                    "retryable": True,
                },
                "execution_ids": ["exe-partial-1"],
            },
        ), patch(
            "app.fg_events.deliver_staged_completion_events"
        ) as deliver:
            result = execute_service_execution(auth, "partial-key", body)

        self.assertEqual(result["status"], "PARTIAL")
        deliver.assert_called_once()
        batch = deliver.call_args.args[0]
        self.assertEqual(
            [(kind, event["event_id"]) for kind, event in batch],
            [
                ("audit-events", "audit-" + expected),
                ("usage-events", "usage-" + expected),
            ],
        )
        self.assertEqual(batch[0][1]["outcome"], "partial")
        self.assertEqual(
            batch[0][1]["correlation"]["service_execution_id"],
            expected,
        )

    def test_service_partial_without_child_execution_still_stages_events(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        body = {
            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
            "arguments": {"order_id": "SO1002", "target_quantity": 350},
        }
        expected = service_execution_id_for(auth.principal, "partial-no-child")
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ), patch(
            "app.fg_service_invoke.e.detail",
            return_value=FG_REPLENISHMENT_GAP_V11,
        ), patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "status": "PUBLISHED",
            }],
        ), patch(
            "app.fg_service_invoke.e.invoke",
            return_value={
                "status": "PARTIAL",
                "data": {"summary": "partial"},
                "steps": [],
                "execution_ids": [],
                "error": {
                    "code": "EXECUTION_TIMEOUT",
                    "message": "provider timed out before child execution",
                    "retryable": True,
                },
            },
        ), patch(
            "app.fg_events.deliver_staged_completion_events"
        ) as deliver:
            result = execute_service_execution(auth, "partial-no-child", body)

        self.assertEqual(result["status"], "PARTIAL")
        deliver.assert_called_once()
        batch = deliver.call_args.args[0]
        self.assertEqual(
            [(kind, event["event_id"]) for kind, event in batch],
            [
                ("audit-events", "audit-" + expected),
                ("usage-events", "usage-" + expected),
            ],
        )
        self.assertNotIn("execution_id", batch[0][1]["correlation"])
        self.assertNotIn("execution_id", batch[1][1])

    def test_completion_events_use_service_execution_id(self):
        captured = []
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
            "turn_id": "turn1",
        }
        with patch.dict(
            os.environ,
            {
                "DE_FG_URL": "http://callback.invalid",
                "COGNARA_SERVICE_TOKEN": "fixture-token",
            },
            clear=False,
        ), patch(
            "app.fg_events._enqueue_outbox_batch",
            side_effect=lambda _headers, batch: captured.extend(batch),
        ), patch(
            "app.fg_events.flush_event_outbox",
            return_value=2,
        ):
            fg_events.deliver_service_completion_events(
                {},
                principal,
                "replenishment-gap",
                "exe-1",
                service_execution_id="svc_stable_1",
            )
        self.assertEqual(
            [(kind, event["event_id"]) for kind, event in captured],
            [
                ("audit-events", "audit-svc_stable_1"),
                ("usage-events", "usage-svc_stable_1"),
            ],
        )
        audit = captured[0][1]
        occurred_at = datetime.fromisoformat(audit["occurred_at"])
        self.assertEqual(occurred_at.utcoffset(), timezone.utc.utcoffset(None))
        self.assertTrue(audit["occurred_at"].endswith("+00:00"))
        self.assertEqual(
            audit["correlation"]["service_execution_id"],
            "svc_stable_1",
        )


if __name__ == "__main__":
    unittest.main()
