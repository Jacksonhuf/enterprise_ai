"""R13 stages completion events with the result and recovers the gap."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_events, fg_idempotency, fg_service_invoke


PRINCIPAL = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
}
BODY = {
    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {"order_id": "SO1002", "target_quantity": 350},
    "correlation_context": {
        "turn_id": "stage-turn",
        "application_release_id": "stage-release",
        "assistant_message_id": "stage-message",
        "tool_call_id": "stage-tool",
    },
}


class CompletionEventRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.completion_data = patch.object(
            fg_idempotency,
            "DATA_DIR",
            Path(self.temporary.name),
        )
        self.completion_data.start()
        self.env = patch.dict(
            os.environ,
            {
                "DE_FG_URL": "",
                "COGNARA_SERVICE_TOKEN": "stage-token",
            },
            clear=False,
        )
        self.env.start()
        self.flush_lock = patch.object(fg_events, "_flush_lock", threading.Lock())
        self.flush_lock.start()

    def tearDown(self):
        self.flush_lock.stop()
        self.env.stop()
        self.completion_data.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_event_batch_survives_completion_save_then_delivery_failure(self):
        auth = Mock()
        auth.principal = PRINCIPAL
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        definition = {
            "service_id": "replenishment-gap",
            "version": "v1.1",
            "status": "PUBLISHED",
        }
        result = {
            "status": "SUCCESS",
            "result": {"summary": "ok"},
            "steps": [
                {
                    "id": "s1",
                    "execution_id": "exe_stage_1",
                    "status": "SUCCESS",
                }
            ],
        }

        with patch("app.e.detail", return_value=definition), patch(
            "app.e.catalog",
            return_value=[definition],
        ), patch(
            "app.fg_service_invoke.service_steps_allowed",
        ), patch(
            "app.fg_service_invoke.validate_service_arguments",
        ), patch(
            "app.e.invoke",
            return_value=result,
        ), patch(
            "app.fg_events.deliver_staged_completion_events",
            side_effect=OSError("outbox unavailable"),
        ):
            payload = fg_service_invoke.execute_service_execution(
                auth,
                "stage-key-1",
                BODY,
            )

        self.assertEqual(payload["status"], "SUCCESS")
        pending = fg_idempotency.pending_completion_events()
        self.assertEqual(len(pending), 1)
        self.assertEqual(len(pending[0][1]["pending_completion_events"]), 2)
        sid = pending[0][1]["service_execution_id"]
        self.assertEqual(fg_events._load_outbox(), [])

        self.assertEqual(fg_events.recover_pending_completion_events(), 1)
        rows = fg_events._load_outbox()
        self.assertEqual(
            [(row["kind"], row["event"]["event_id"]) for row in rows],
            [
                ("audit-events", "audit-" + sid),
                ("usage-events", "usage-" + sid),
            ],
        )
        self.assertEqual(fg_idempotency.pending_completion_events(), [])

    def test_completion_save_failure_sends_no_event(self):
        auth = Mock()
        auth.principal = PRINCIPAL
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        definition = {
            "service_id": "replenishment-gap",
            "version": "v1.1",
            "status": "PUBLISHED",
        }
        result = {
            "status": "SUCCESS",
            "result": {"summary": "ok"},
            "steps": [
                {
                    "id": "s1",
                    "execution_id": "exe_stage_fail",
                    "status": "SUCCESS",
                }
            ],
        }

        with patch("app.e.detail", return_value=definition), patch(
            "app.e.catalog",
            return_value=[definition],
        ), patch(
            "app.fg_service_invoke.service_steps_allowed",
        ), patch(
            "app.fg_service_invoke.validate_service_arguments",
        ), patch(
            "app.e.invoke",
            return_value=result,
        ), patch(
            "app.fg_service_invoke.save_completed",
            side_effect=OSError("completion disk full"),
        ), patch(
            "app.fg_events.deliver_staged_completion_events",
        ) as deliver:
            with self.assertRaises(OSError):
                fg_service_invoke.execute_service_execution(
                    auth,
                    "stage-key-fail",
                    BODY,
                )

        deliver.assert_not_called()
        self.assertEqual(fg_events._load_outbox(), [])
        self.assertEqual(fg_idempotency.pending_completion_events(), [])

    def test_successful_enqueue_clears_pending_marker_immediately(self):
        auth = Mock()
        auth.principal = PRINCIPAL
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        definition = {
            "service_id": "replenishment-gap",
            "version": "v1.1",
            "status": "PUBLISHED",
        }
        result = {
            "status": "SUCCESS",
            "result": {"summary": "ok"},
            "steps": [
                {
                    "id": "s1",
                    "execution_id": "exe_stage_clear",
                    "status": "SUCCESS",
                }
            ],
        }

        with patch("app.e.detail", return_value=definition), patch(
            "app.e.catalog",
            return_value=[definition],
        ), patch(
            "app.fg_service_invoke.service_steps_allowed",
        ), patch(
            "app.fg_service_invoke.validate_service_arguments",
        ), patch(
            "app.e.invoke",
            return_value=result,
        ), patch(
            "app.fg_events.deliver_staged_completion_events",
        ):
            payload = fg_service_invoke.execute_service_execution(
                auth,
                "stage-key-clear",
                BODY,
            )

        self.assertEqual(payload["status"], "SUCCESS")
        self.assertEqual(fg_idempotency.pending_completion_events(), [])

    def test_recovery_is_idempotent_by_event_id(self):
        audit, usage = fg_events.service_completion_events(
            PRINCIPAL,
            "svc-1",
            "svc_stage_2",
            "exe_stage_2",
        )
        batch = [
            {"kind": "audit-events", "event": audit},
            {"kind": "usage-events", "event": usage},
        ]
        digest = fg_idempotency.request_digest(BODY)
        owner = fg_idempotency.owner_key(PRINCIPAL)
        fg_idempotency.save_completed(
            owner,
            "SERVICE_EXECUTION",
            "stage-key-2",
            digest,
            {"status": "SUCCESS"},
            execution_id="exe_stage_2",
            service_execution_id="svc_stage_2",
            service_ref=BODY["service_ref"],
            dependency_snapshot_ref="snapshot_stage_2",
            principal=PRINCIPAL,
            resource={
                "type": "SERVICE",
                "id": "replenishment-gap",
                "actions": ["service.invoke"],
            },
            pending_completion_events=batch,
        )

        self.assertEqual(fg_events.recover_pending_completion_events(), 1)
        self.assertEqual(len(fg_events._load_outbox()), 2)
        # Re-stage without clearing to model a crash after durable enqueue.
        fg_idempotency.save_completed(
            owner,
            "SERVICE_EXECUTION",
            "stage-key-2",
            digest,
            {"status": "SUCCESS"},
            execution_id="exe_stage_2",
            service_execution_id="svc_stage_2",
            service_ref=BODY["service_ref"],
            dependency_snapshot_ref="snapshot_stage_2",
            principal=PRINCIPAL,
            resource={
                "type": "SERVICE",
                "id": "replenishment-gap",
                "actions": ["service.invoke"],
            },
            pending_completion_events=batch,
        )
        self.assertEqual(fg_events.recover_pending_completion_events(), 1)
        self.assertEqual(len(fg_events._load_outbox()), 2)

    def test_recovery_rejects_same_event_id_with_different_content(self):
        audit, usage = fg_events.service_completion_events(
            PRINCIPAL,
            "svc-1",
            "svc_conflict_1",
            "exe_conflict_1",
        )
        conflict = {
            **audit,
            "outcome": "different-private-content",
        }
        fg_events._enqueue_outbox_batch(
            {},
            [("audit-events", conflict)],
        )
        before = fg_events._load_outbox()
        batch = [
            {"kind": "audit-events", "event": audit},
            {"kind": "usage-events", "event": usage},
        ]
        digest = fg_idempotency.request_digest(BODY)
        owner = fg_idempotency.owner_key(PRINCIPAL)
        fg_idempotency.save_completed(
            owner,
            "SERVICE_EXECUTION",
            "stage-key-conflict",
            digest,
            {"status": "SUCCESS"},
            execution_id="exe_conflict_1",
            service_execution_id="svc_conflict_1",
            service_ref=BODY["service_ref"],
            dependency_snapshot_ref="snapshot_conflict_1",
            principal=PRINCIPAL,
            resource={
                "type": "SERVICE",
                "id": "replenishment-gap",
                "actions": ["service.invoke"],
            },
            pending_completion_events=batch,
        )

        with self.assertLogs("app.fg_events", level="WARNING"):
            self.assertEqual(fg_events.recover_pending_completion_events(), 0)
        self.assertEqual(fg_events._load_outbox(), before)
        self.assertEqual(len(fg_idempotency.pending_completion_events()), 1)


if __name__ == "__main__":
    unittest.main()
