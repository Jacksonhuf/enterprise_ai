"""After async SUCCEEDED, idempotency lookup returns COMPLETED."""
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

from app.fg_idempotency import request_digest


class AsyncTaskIdempotencyLookupTests(unittest.TestCase):
    def test_lookup_completed_after_async_success(self):
        from app.fg_api import app

        idem = "async-idem-lookup-align"
        body = {
            "operation": "SERVICE_EXECUTION",
            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
            "channel": "INTERNAL_APPLICATION",
            "arguments": {"order_id": "SO1002", "target_quantity": 350},
            "correlation_context": {
                "turn_id": "async-idem-turn",
                "application_release_id": "async-idem-release",
                "assistant_message_id": "async-idem-message",
                "tool_call_id": "async-idem-tool",
            },
        }
        submit_headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-idem-submit-1",
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": idem,
        }
        lookup_headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-task-idem-lookup-1",
            "X-Invocation-Purpose": "execution_recovery",
        }
        digest = request_digest(body)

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

        payload = {
            "status": "SUCCESS",
            "result": {"summary": "ok"},
            "step_executions": [{"id": "gap-calculation", "status": "SUCCESS", "execution_id": "exe_async_1"}],
        }

        def _fake_execute(auth, idem, body):
            from app.fg_idempotency import owner_key, save_completed

            owner = owner_key(auth.principal)
            save_completed(
                owner,
                "SERVICE_EXECUTION",
                idem,
                digest,
                payload,
                execution_id="exe_async_1",
                service_execution_id="svc_" + idem[:24],
                principal=auth.principal,
                resource={"type": "SERVICE", "id": body["service_ref"]["service_id"],
                          "actions": ["service.invoke"]},
            )
            return payload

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
                    with patch("app.fg_async_tasks.execute_service_execution", side_effect=_fake_execute):
                        client = TestClient(app)
                        submit = client.post("/internal/v1/async-tasks", json=body, headers=submit_headers)
                        self.assertEqual(submit.status_code, 200, submit.text)
                        task_id = submit.json()["task_id"]
                        deadline = time.time() + 8
                        while time.time() < deadline:
                            poll = client.get(
                                f"/internal/v1/async-tasks/{task_id}",
                                headers={**submit_headers, "X-Invocation-Purpose": "execution_recovery"},
                            )
                            if poll.json().get("state") == "SUCCEEDED":
                                break
                            time.sleep(0.05)
                        lookup = client.post(
                            "/internal/v1/execution-requests/lookup",
                            json={
                                "operation": "SERVICE_EXECUTION",
                                "idempotency_key": idem,
                                "request_digest": digest,
                            },
                            headers=lookup_headers,
                        ).json()
        self.assertEqual(lookup.get("state"), "COMPLETED")
        self.assertEqual(lookup.get("service_result", {}).get("status"), "SUCCESS")


if __name__ == "__main__":
    unittest.main()
