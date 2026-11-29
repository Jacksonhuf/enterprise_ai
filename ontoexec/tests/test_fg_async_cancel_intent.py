"""Async task cancellation records intent even without cooperative abort."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_abort_signal, fg_async_tasks, fg_cancel_intent
from app.errors import DeError


TASK_ID = "atask_" + "a" * 24
SERVICE_EXECUTION_ID = "svc_async_cancel_1"


class AsyncCancelIntentTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()

    def tearDown(self):
        self.data.stop()
        self.temporary.cleanup()

    def _seed_running(self):
        fg_async_tasks._save(
            {
                TASK_ID: {
                    "task_id": TASK_ID,
                    "operation": "SERVICE_EXECUTION",
                    "state": "RUNNING",
                    "owner": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                    "service_ref": {
                        "service_id": "replenishment-gap",
                        "version": "v1.1",
                    },
                    "idempotency_key": "async-cancel-intent",
                    "request_digest": "sha256:" + "a" * 64,
                    "service_execution_id": SERVICE_EXECUTION_ID,
                    "result": None,
                    "error": None,
                    "created_at": "2026-11-29T00:00:00Z",
                    "updated_at": "2026-11-29T00:00:00Z",
                }
            }
        )

    def test_cancel_received_persists_intent_without_claiming_abort(self):
        self._seed_running()
        with patch.dict(
            os.environ,
            {"DE_FG_ASYNC_ABORT": "0"},
            clear=False,
        ):
            first = fg_async_tasks.cancel_task(TASK_ID)
            second = fg_async_tasks.cancel_task(TASK_ID)

        self.assertEqual(first["status"], "CANCEL_RECEIVED")
        self.assertEqual(second["status"], "CANCEL_RECEIVED")
        self.assertTrue(fg_cancel_intent.has_intent(SERVICE_EXECUTION_ID))
        self.assertFalse(fg_abort_signal.abort_requested(SERVICE_EXECUTION_ID))
        self.assertEqual(fg_async_tasks.get_task(TASK_ID)["state"], "RUNNING")
        lookup = fg_cancel_intent.enrich_lookup(
            "SERVICE_EXECUTION",
            {
                "operation": "SERVICE_EXECUTION",
                "state": "UNKNOWN",
                "safe_to_resubmit_same_key": False,
            },
            {"async_task_id": TASK_ID},
        )
        self.assertEqual(lookup["state"], "IN_PROGRESS")
        self.assertTrue(lookup["cancel_intent_recorded"])

    def test_intent_store_failure_does_not_return_false_success(self):
        self._seed_running()
        with patch.dict(
            os.environ,
            {"DE_FG_ASYNC_ABORT": "0"},
            clear=False,
        ), patch(
            "app.fg_cancel_intent.record_intent",
            side_effect=OSError("private intent failure"),
        ), self.assertRaises(DeError) as result:
            fg_async_tasks.cancel_task(TASK_ID)

        self.assertEqual(result.exception.code, "INTERNAL_ERROR")
        self.assertNotIn("private", result.exception.message)
        self.assertFalse(result.exception.detail["cancel_intent_recorded"])
        self.assertFalse(fg_cancel_intent.has_intent(SERVICE_EXECUTION_ID))

    def test_abort_signal_failure_preserves_recorded_intent(self):
        self._seed_running()
        with patch.dict(
            os.environ,
            {"DE_FG_ASYNC_ABORT": "1"},
            clear=False,
        ), patch(
            "app.fg_abort_signal.request_abort",
            side_effect=OSError("private abort failure"),
        ), self.assertRaises(DeError) as result:
            fg_async_tasks.cancel_task(TASK_ID)

        self.assertEqual(result.exception.code, "INTERNAL_ERROR")
        self.assertNotIn("private", result.exception.message)
        self.assertTrue(result.exception.detail["cancel_intent_recorded"])
        self.assertFalse(result.exception.detail["downstream_abort_signaled"])
        self.assertTrue(fg_cancel_intent.has_intent(SERVICE_EXECUTION_ID))
        self.assertFalse(fg_abort_signal.abort_requested(SERVICE_EXECUTION_ID))


if __name__ == "__main__":
    unittest.main()
