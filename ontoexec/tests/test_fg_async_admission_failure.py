"""Async admission failures leave a truthful terminal task record."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_async_tasks
from app.errors import DeError


BODY = {
    "operation": "SERVICE_EXECUTION",
    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {"order_id": "SO1002", "target_quantity": 350},
    "correlation_context": {
        "turn_id": "admission-turn",
        "application_release_id": "admission-release",
        "assistant_message_id": "admission-message",
        "tool_call_id": "admission-tool",
    },
}


def _auth():
    auth = Mock()
    auth.principal = {
        "tenant_id": "42",
        "actor_user_id": "u1",
        "application_id": "app1",
    }
    return auth


class AsyncAdmissionFailureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.env = patch.dict(os.environ, {"DE_FG_ASYNC_TASKS": "1"}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.data.stop()
        self.temporary.cleanup()

    def assert_unstarted_failure(self, task_id):
        task = fg_async_tasks.get_task(task_id)
        self.assertIsNotNone(task)
        self.assertEqual(task["state"], "FAILED")
        self.assertIsNone(task["result"])
        self.assertEqual(task["error"]["code"], "INTERNAL_ERROR")
        self.assertFalse(task["error"]["retryable"])
        self.assertTrue(task["error"]["detail"]["recovery_required"])
        self.assertTrue(task["error"]["detail"]["admission_failed"])
        self.assertFalse(task["error"]["detail"]["safe_to_resubmit_same_key"])
        self.assertNotIn("private", task["error"]["message"])

    def test_service_lease_failure_does_not_leave_pending_task(self):
        auth = _auth()
        with patch(
            "app.fg_async_recovery.acquire_worker_lease",
            return_value=None,
        ), patch(
            "app.fg_sync_runtime.acquire_service_lease",
            side_effect=RuntimeError("private lease failure"),
        ), self.assertRaises(DeError) as result:
            fg_async_tasks.submit_service_task(auth, "admission-lease", BODY)

        self.assertEqual(result.exception.code, "INTERNAL_ERROR")
        task_id = fg_async_tasks.task_id_for_idempotency(
            "admission-lease",
            {
                "tenant_id": "42",
                "actor_user_id": "u1",
                "application_id": "app1",
            },
        )
        self.assert_unstarted_failure(task_id)

    def test_worker_start_failure_does_not_leave_pending_task(self):
        auth = _auth()
        with patch(
            "app.fg_async_recovery.acquire_worker_lease",
            return_value=None,
        ), patch(
            "app.fg_sync_runtime.acquire_service_lease",
            return_value=None,
        ), patch(
            "app.fg_async_tasks._start_service_worker",
            side_effect=RuntimeError("private start failure"),
        ), self.assertRaises(DeError) as result:
            fg_async_tasks.submit_service_task(auth, "admission-start", BODY)

        self.assertEqual(result.exception.code, "INTERNAL_ERROR")
        task_id = fg_async_tasks.task_id_for_idempotency(
            "admission-start",
            {
                "tenant_id": "42",
                "actor_user_id": "u1",
                "application_id": "app1",
            },
        )
        self.assert_unstarted_failure(task_id)

        replay = fg_async_tasks.submit_service_task(
            auth,
            "admission-start",
            BODY,
        )
        self.assertEqual(replay["state"], "FAILED")
        self.assertNotIn("result", replay)


if __name__ == "__main__":
    unittest.main()
