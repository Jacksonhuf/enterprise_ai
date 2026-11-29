"""Async task extension routes require a bounded request ID before work."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api
from app.errors import DeError


HEADERS = {
    "Authorization": "Bearer async-request-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "async-request-1",
    "X-Invocation-Purpose": "application_turn",
    "Idempotency-Key": "async-request-key",
}
BODY = {
    "operation": "SERVICE_EXECUTION",
    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {"order_id": "SO1002", "target_quantity": 350},
    "correlation_context": {
        "turn_id": "async-request-turn",
        "application_release_id": "async-request-release",
        "assistant_message_id": "async-request-message",
        "tool_call_id": "async-request-tool",
    },
}


def _callback(calls):
    def callback(url, **kwargs):
        calls.append(url)
        body = (
            {
                "active": True,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
            }
            if url.endswith("identity/introspect")
            else {"decision": "ALLOW", "policy_revision": "p1"}
        )
        return httpx.Response(
            200,
            json=body,
            request=httpx.Request("POST", url),
        )

    return callback


class AsyncRequestIDTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "async-request-token",
                "DE_FG_URL": "http://callback.invalid",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_FG_ASYNC_TASKS": "1",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_all_async_routes_reject_bad_request_id_before_work(self):
        operations = (
            (
                "submit",
                "post",
                "/internal/v1/async-tasks",
                BODY,
                "application_turn",
            ),
            (
                "poll",
                "get",
                "/internal/v1/async-tasks/atask_" + "a" * 24,
                None,
                "execution_recovery",
            ),
            (
                "cancel",
                "post",
                "/internal/v1/async-tasks/atask_" + "a" * 24 + "/cancel",
                {},
                "execution_cancel",
            ),
        )

        for invalid_id in (None, "bad id!", "x" * 129):
            for name, method, path, body, purpose in operations:
                headers = {
                    **HEADERS,
                    "X-Invocation-Purpose": purpose,
                }
                if invalid_id is None:
                    headers.pop("X-Request-ID")
                else:
                    headers["X-Request-ID"] = invalid_id
                calls = []
                with self.subTest(request_id=invalid_id, operation=name), patch(
                    "app.fg_api.httpx.post",
                    side_effect=_callback(calls),
                ), patch(
                    "app.fg_async_tasks.submit_service_task"
                ) as submit, patch(
                    "app.fg_async_tasks.authorized_task"
                ) as authorized, patch(
                    "app.fg_async_tasks.cancel_task"
                ) as cancel:
                    response = self.client.request(
                        method,
                        path,
                        headers=headers,
                        json=body,
                    )
                self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(
                    response.json()["error"]["code"],
                    "INVALID_REQUEST",
                )
                self.assertTrue(
                    response.json()["request_id"].startswith("request_")
                )
                self.assertFalse(
                    any(url.endswith("authorization/check") for url in calls)
                )
                submit.assert_not_called()
                authorized.assert_not_called()
                cancel.assert_not_called()

    def test_unexpected_async_failures_use_safe_internal_error(self):
        operations = (
            (
                "submit",
                "post",
                "/internal/v1/async-tasks",
                BODY,
                "application_turn",
                "submit_service_task",
            ),
            (
                "poll",
                "get",
                "/internal/v1/async-tasks/atask_" + "a" * 24,
                None,
                "execution_recovery",
                "authorized_task",
            ),
            (
                "cancel",
                "post",
                "/internal/v1/async-tasks/atask_" + "a" * 24 + "/cancel",
                {},
                "execution_cancel",
                "authorized_task",
            ),
        )

        for index, (name, method, path, body, purpose, target) in enumerate(
            operations,
            start=1,
        ):
            headers = {
                **HEADERS,
                "X-Request-ID": f"async-unexpected-{index}",
                "X-Invocation-Purpose": purpose,
            }
            with self.subTest(operation=name), patch(
                "app.fg_api.httpx.post",
                side_effect=_callback([]),
            ), patch(
                f"app.fg_async_tasks.{target}",
                side_effect=RuntimeError("private async failure"),
            ):
                response = self.client.request(
                    method,
                    path,
                    headers=headers,
                    json=body,
                )
            self.assertEqual(response.status_code, 500, response.text)
            self.assertEqual(
                response.json(),
                {
                    "request_id": headers["X-Request-ID"],
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "执行服务发生未预期异常",
                        "retryable": True,
                    },
                },
            )
            self.assertNotIn("private async failure", response.text)

    def test_async_controlled_errors_use_formal_envelope(self):
        operations = (
            (
                "submit",
                "post",
                "/internal/v1/async-tasks",
                BODY,
                "application_turn",
                "submit_service_task",
                DeError("INVALID_REQUEST", "controlled submit rejection", detail={"secret": "value"}),
            ),
            (
                "poll",
                "get",
                "/internal/v1/async-tasks/atask_" + "b" * 24,
                None,
                "execution_recovery",
                "authorized_task",
                DeError("AUTHORIZATION_DENIED", "controlled poll rejection", detail={"secret": "value"}),
            ),
            (
                "cancel",
                "post",
                "/internal/v1/async-tasks/atask_" + "b" * 24 + "/cancel",
                {},
                "execution_cancel",
                "authorized_task",
                DeError("ASSET_UNAVAILABLE", "controlled cancel rejection", detail={"secret": "value"}),
            ),
        )

        for index, (name, method, path, body, purpose, target, error) in enumerate(
            operations,
            start=1,
        ):
            headers = {
                **HEADERS,
                "X-Request-ID": f"async-controlled-{index}",
                "X-Invocation-Purpose": purpose,
            }
            with self.subTest(operation=name), patch(
                "app.fg_api.httpx.post",
                side_effect=_callback([]),
            ), patch(
                f"app.fg_async_tasks.{target}",
                side_effect=error,
            ):
                response = self.client.request(
                    method,
                    path,
                    headers=headers,
                    json=body,
                )
            self.assertEqual(
                set(response.json()["error"]),
                {"code", "message", "retryable"},
            )
            self.assertEqual(response.json()["error"]["code"], error.code)
            self.assertNotIn("private", response.text)
            self.assertNotIn("secret", response.text)
            self.assertNotIn("stage", response.json()["error"])
            self.assertNotIn("detail", response.json()["error"])


if __name__ == "__main__":
    unittest.main()
