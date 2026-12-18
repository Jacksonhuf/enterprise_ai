"""Async queue with real execute_service_execution and a temporary data plane."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import uuid
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, d1, d3, fg_idempotency, store
from app.fg_api import app
from app.fg_support import ensure_data_plane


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


class AsyncTaskE2ETests(unittest.TestCase):
    def test_real_service_execution_via_async_queue(self):
        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-e2e-1",
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": f"async-e2e-{uuid.uuid4().hex}",
        }
        poll_headers = {**headers, "X-Invocation-Purpose": "execution_recovery"}

        with tempfile.TemporaryDirectory() as directory:
            self._exercise_queue(Path(directory), headers, poll_headers)

    def _exercise_queue(self, data_dir, headers, poll_headers):
        db_path = data_dir / "platform.db"
        with unittest.mock.patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "test-token",
                "DE_FG_URL": "http://127.0.0.1:9",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_FG_ASYNC_TASKS": "1",
                "DE_DATA_DIR": str(data_dir),
                "DE_MODULE_TRACE_LOG": str(data_dir / "module_trace.jsonl"),
            },
            clear=False,
        ), patch.object(config, "DATA_DIR", data_dir), patch.object(
            config, "PLATFORM_DB", db_path
        ), patch.object(d1, "DATA_DIR", data_dir), patch.object(
            d3, "DATA_DIR", data_dir
        ), patch.object(fg_idempotency, "DATA_DIR", data_dir), patch.object(
            store, "PLATFORM_DB", db_path
        ):
            store.init()
            ensure_data_plane()
            with patch("app.fg_api.httpx.post", side_effect=_mock_post):
                with patch("app.fg_events.httpx.post", side_effect=_mock_post):
                    client = TestClient(app)
                    submit = client.post(
                        "/internal/v1/async-tasks",
                        json={
                            "operation": "SERVICE_EXECUTION",
                            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                            "channel": "INTERNAL_APPLICATION",
                            "arguments": {"order_id": "SO1002", "target_quantity": 350},
                            "correlation_context": {
                                "turn_id": "async-e2e-turn",
                                "application_release_id": "async-e2e-release",
                                "assistant_message_id": "async-e2e-message",
                                "tool_call_id": "async-e2e-tool",
                            },
                        },
                        headers=headers,
                    )
                    self.assertEqual(submit.status_code, 200)
                    task_id = submit.json()["task_id"]
                    deadline = time.time() + 15
                    state = "PENDING"
                    body = {}
                    while time.time() < deadline:
                        poll = client.get(f"/internal/v1/async-tasks/{task_id}", headers=poll_headers)
                        body = poll.json()
                        state = body.get("state")
                        if state in ("SUCCEEDED", "FAILED"):
                            break
                        time.sleep(0.1)
                    self.assertEqual(state, "SUCCEEDED", body)
                    self.assertEqual(body.get("result", {}).get("status"), "SUCCESS", body)


if __name__ == "__main__":
    unittest.main()
