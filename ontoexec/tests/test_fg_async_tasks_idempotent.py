"""Resubmitting async task with same Idempotency-Key returns same task view."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch


class AsyncTaskIdempotentSubmitTests(unittest.TestCase):
    def test_duplicate_submit_same_task_id(self):
        from app.fg_api import app

        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-idempotent-1",
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": "async-idem-dup",
        }

        def _mock_post(url, **kwargs):
            class _Resp:
                status_code = 200

                def raise_for_status(self):
                    return None

                def json(self):
                    if "authorization/check" in url:
                        return {"decision": "ALLOW"}
                    return {
                        "active": True,
                        "principal_context": {
                            "tenant_id": "42",
                            "actor_user_id": "u1",
                            "application_id": "app1",
                        },
                    }

            return _Resp()

        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": "http://127.0.0.1:9",
                    "DE_FG_ASYNC_TASKS": "1",
                    "DE_DATA_DIR": tmp,
                },
                clear=False,
            ):
                from app import config as de_config

                importlib.reload(de_config)
                with patch("app.fg_api.httpx.post", side_effect=_mock_post):
                    with patch("app.fg_async_tasks.execute_service_execution", return_value={"status": "SUCCESS"}):
                        with TestClient(app) as client:
                            body = {
                                "operation": "SERVICE_EXECUTION",
                                "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                                "channel": "INTERNAL_APPLICATION",
                                "arguments": {"order_id": "SO1002", "target_quantity": 350},
                                "correlation_context": {
                                    "turn_id": "async-idempotent-turn",
                                    "application_release_id": "async-idempotent-release",
                                    "assistant_message_id": "async-idempotent-message",
                                    "tool_call_id": "async-idempotent-tool",
                                },
                            }
                            first = client.post("/internal/v1/async-tasks", json=body, headers=headers).json()
                            second = client.post("/internal/v1/async-tasks", json=body, headers=headers).json()
        self.assertEqual(first["task_id"], second["task_id"])
        self.assertIn(second["state"], {first["state"], "RUNNING", "SUCCEEDED"})


if __name__ == "__main__":
    unittest.main()
