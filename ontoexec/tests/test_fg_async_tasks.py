"""Async task queue submit/poll/cancel (DE_FG_ASYNC_TASKS)."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch


def _mock_post(url, **kwargs):
    class _Resp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            if "authorization/check" in url:
                return {"decision": "ALLOW", "policy_revision": "p1"}
            return {
                "active": True,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
            }

    return _Resp()


class AsyncTaskQueueTests(unittest.TestCase):
    def test_submit_poll_succeeds(self):
        from app.fg_api import app

        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-queue-1",
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": "async-task-so1002",
        }

        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": "http://127.0.0.1:9",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_DATA_DIR": tmp,
                    "DE_FG_ASYNC_TASKS": "1",
                    "DE_FG_ASYNC_POLL_MS": "100",
                },
                clear=False,
            ):
                from app import config as de_config

                importlib.reload(de_config)
                with patch("app.fg_api.httpx.post", side_effect=_mock_post):
                    with patch("app.fg_events.httpx.post", side_effect=_mock_post):

                        def _fake_execute(_auth, _idem, _body):
                            time.sleep(0.08)
                            return {"status": "SUCCESS", "result": {"summary": "ok"}, "step_executions": []}

                        with patch("app.fg_async_tasks.execute_service_execution", side_effect=_fake_execute):
                            client = TestClient(app)
                            submit = client.post(
                                "/internal/v1/async-tasks",
                                json={
                                    "operation": "SERVICE_EXECUTION",
                                    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                                    "channel": "INTERNAL_APPLICATION",
                                    "arguments": {"order_id": "SO1002", "target_quantity": 350},
                                    "correlation_context": {
                                        "turn_id": "async-queue-turn",
                                        "application_release_id": "async-queue-release",
                                        "assistant_message_id": "async-queue-message",
                                        "tool_call_id": "async-queue-tool",
                                    },
                                },
                                headers=headers,
                            )
                            self.assertEqual(submit.status_code, 200)
                            task_id = submit.json()["task_id"]
                            poll_headers = {**headers, "X-Invocation-Purpose": "execution_recovery"}
                            deadline = time.time() + 8
                            state = "PENDING"
                            poll = None
                            while time.time() < deadline:
                                poll = client.get(f"/internal/v1/async-tasks/{task_id}", headers=poll_headers)
                                state = poll.json().get("state")
                                if state == "SUCCEEDED":
                                    break
                                time.sleep(0.05)
                            self.assertEqual(state, "SUCCEEDED")
                            self.assertIn("result", poll.json())

    def test_cancel_pending_task(self):
        from app.fg_api import app

        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-cancel-1",
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": "async-cancel-pending",
        }

        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": "http://127.0.0.1:9",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_DATA_DIR": tmp,
                    "DE_FG_ASYNC_TASKS": "1",
                    "DE_FG_ASYNC_ABORT": "1",
                },
                clear=False,
            ):
                from app import config as de_config

                importlib.reload(de_config)
                with patch("app.fg_api.httpx.post", side_effect=_mock_post):
                    with patch("app.fg_events.httpx.post", side_effect=_mock_post):

                        def _slow_execute(_auth, _idem, _body):
                            time.sleep(2.0)
                            return {"status": "SUCCESS", "result": {}}

                        with patch("app.fg_async_tasks.execute_service_execution", side_effect=_slow_execute):
                            client = TestClient(app)
                            submit = client.post(
                                "/internal/v1/async-tasks",
                                json={
                                    "operation": "SERVICE_EXECUTION",
                                    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                                    "channel": "INTERNAL_APPLICATION",
                                    "arguments": {"order_id": "SO1002", "target_quantity": 350},
                                    "correlation_context": {
                                        "turn_id": "async-cancel-turn",
                                        "application_release_id": "async-cancel-release",
                                        "assistant_message_id": "async-cancel-message",
                                        "tool_call_id": "async-cancel-tool",
                                    },
                                },
                                headers=headers,
                            )
                            task_id = submit.json()["task_id"]
                            time.sleep(0.05)
                            cancel_headers = {**headers, "X-Invocation-Purpose": "execution_cancel"}
                            cancel = client.post(
                                f"/internal/v1/async-tasks/{task_id}/cancel",
                                json={},
                                headers=cancel_headers,
                            )
                            self.assertIn(
                                cancel.json().get("status"),
                                ("CANCELED", "CANCEL_ACCEPTED", "CANCEL_RECEIVED"),
                            )
                            from app import fg_async_tasks
                            self.assertTrue(
                                fg_async_tasks.wait_for_async_tasks(timeout=5)
                            )


if __name__ == "__main__":
    unittest.main()
