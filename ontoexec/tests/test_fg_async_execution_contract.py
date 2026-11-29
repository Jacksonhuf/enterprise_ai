"""Async service tasks reuse the frozen service-execution request contract."""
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
        "turn_id": "async-turn",
        "application_release_id": "async-release",
        "assistant_message_id": "async-message",
        "tool_call_id": "async-tool",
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


class AsyncExecutionContractTests(unittest.TestCase):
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

    def test_contract_violations_are_rejected_before_ownership_and_authorization(self):
        invalid_cases = []
        for field in (
            "service_ref",
            "channel",
            "arguments",
            "correlation_context",
        ):
            body = dict(BODY)
            body.pop(field)
            invalid_cases.append(body)
        invalid_cases.extend(
            (
                {**BODY, "channel": "EXTERNAL"},
                {**BODY, "arguments": []},
                {**BODY, "service_ref": []},
                {
                    **BODY,
                    "service_ref": {"service_id": 1, "version": "v1.1"},
                },
                {
                    **BODY,
                    "correlation_context": {"turn_id": "async-turn"},
                },
                {**BODY, "unknown": True},
            )
        )

        for body in invalid_cases:
            auth = _auth()
            with self.subTest(body=body), self.assertRaises(DeError) as result:
                fg_async_tasks.submit_service_task(auth, "async-contract-key", body)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")
            auth.check.assert_not_called()
            self.assertFalse(fg_async_tasks._path().exists())

        auth = _auth()
        with self.assertRaises(DeError) as result:
            fg_async_tasks.submit_service_task(
                auth, "async-contract-key", ["not", "object"]
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")
        auth.check.assert_not_called()

    def test_valid_async_service_request_reaches_worker(self):
        auth = _auth()
        with patch(
            "app.fg_async_recovery.acquire_worker_lease",
            return_value=None,
        ), patch(
            "app.fg_sync_runtime.acquire_service_lease",
            return_value=None,
        ), patch(
            "app.fg_async_tasks._start_service_worker"
        ) as start:
            result = fg_async_tasks.submit_service_task(
                auth, "async-contract-key", BODY
            )

        self.assertEqual(result["operation"], "SERVICE_EXECUTION")
        self.assertEqual(result["state"], "PENDING")
        self.assertEqual(result["service_execution_id"][:4], "svc_")
        auth.check.assert_called_once_with(
            "SERVICE", "replenishment-gap", "service.invoke"
        )
        start.assert_called_once()
        self.assertEqual(start.call_args.args[3], BODY)
        self.assertEqual(
            fg_async_tasks.get_task(result["task_id"])["service_ref"],
            BODY["service_ref"],
        )


if __name__ == "__main__":
    unittest.main()
