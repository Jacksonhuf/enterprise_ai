"""lookup with async_task_id when task FAILED."""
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

from app.errors import DeError
from unittest.mock import patch


class AsyncTaskFailedLookupTests(unittest.TestCase):
    def test_lookup_failed_from_async_task(self):
        from app.fg_api import app

        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-failed-submit-1",
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": "async-fail-lookup",
        }
        lookup_headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-failed-lookup-1",
            "X-Invocation-Purpose": "execution_recovery",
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

        def _fail_execute(_auth, _idem, _body):
            raise DeError("EXECUTION_ERROR", "downstream failed")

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
                    with patch("app.fg_async_tasks.execute_service_execution", side_effect=_fail_execute):
                        client = TestClient(app)
                        submit = client.post(
                            "/internal/v1/async-tasks",
                            json={
                                "operation": "SERVICE_EXECUTION",
                                "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                                "channel": "INTERNAL_APPLICATION",
                                "arguments": {},
                                "correlation_context": {
                                    "turn_id": "async-failed-turn",
                                    "application_release_id": "async-failed-release",
                                    "assistant_message_id": "async-failed-message",
                                    "tool_call_id": "async-failed-tool",
                                },
                            },
                            headers=headers,
                        )
                        task_id = submit.json()["task_id"]
                        deadline = time.time() + 8
                        while time.time() < deadline:
                            poll = client.get(
                                f"/internal/v1/async-tasks/{task_id}",
                                headers={**headers, "X-Invocation-Purpose": "execution_recovery"},
                            )
                            if poll.json().get("state") == "FAILED":
                                break
                            time.sleep(0.05)
                        lookup = client.post(
                            "/internal/v1/execution-requests/lookup",
                            json={
                                "operation": "SERVICE_EXECUTION",
                                "idempotency_key": "missing",
                                "request_digest": "sha256:" + "a" * 64,
                                "async_task_id": task_id,
                            },
                            headers=lookup_headers,
                        ).json()
        self.assertEqual(lookup.get("state"), "FAILED")
        self.assertEqual(lookup.get("error", {}).get("code"), "EXECUTION_ERROR")


if __name__ == "__main__":
    unittest.main()
