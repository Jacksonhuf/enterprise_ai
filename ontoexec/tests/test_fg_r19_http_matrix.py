"""R19 service-execution HTTP authorization and retired-version matrix."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, fg_idempotency
from app.errors import DeError
from app.fg_support import FG_REPLENISHMENT_GAP_V11


HEADERS = {
    "Authorization": "Bearer r19-http-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "r19-http-1",
    "X-Invocation-Purpose": "application_turn",
    "Idempotency-Key": "r19-http-key",
}
BODY = {
    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {"order_id": "SO1002", "target_quantity": 350},
    "correlation_context": {
        "turn_id": "r19-turn",
        "application_release_id": "r19-release",
        "assistant_message_id": "r19-message",
        "tool_call_id": "r19-tool",
    },
}


def _callback(decision: str):
    def callback(url, **kwargs):
        if url.endswith("identity/introspect"):
            body = {
                "active": True,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
            }
        else:
            body = {"decision": decision, "policy_revision": "p1"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    return callback


class R19HTTPMatrixTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.idempotency = patch.object(
            fg_idempotency, "DATA_DIR", Path(self.temporary.name)
        )
        self.idempotency.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "r19-http-token",
                "DE_FG_URL": "http://callback.invalid",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_FG_ASYNC_TASKS": "0",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox", return_value=None)
        self.flush.start()
        self.client = TestClient(fg_api.app)
        self.headers = {**HEADERS, "Idempotency-Key": uuid.uuid4().hex}

    def tearDown(self):
        self.client.close()
        self.flush.stop()
        self.env.stop()
        self.idempotency.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_http_denied_service_execution_is_403_without_invoke(self):
        with patch("app.fg_api.httpx.post", side_effect=_callback("DENY")), patch(
            "app.fg_service_invoke.e.invoke"
        ) as invoke:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=self.headers,
                json=BODY,
            )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(response.json()["error"]["code"], "AUTHORIZATION_DENIED")
        invoke.assert_not_called()

    def test_http_retired_service_execution_is_503_without_invoke(self):
        retired = {
            "service_id": "replenishment-gap",
            "version": "v1.1",
            "status": "RETIRED",
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")), patch(
            "app.fg_service_invoke.get_completed", return_value=None
        ), patch(
            "app.fg_service_invoke.digest_conflict", return_value=False
        ), patch(
            "app.fg_service_invoke.e.detail", return_value=FG_REPLENISHMENT_GAP_V11
        ), patch(
            "app.fg_service_invoke.e.catalog", return_value=[retired]
        ), patch(
            "app.fg_service_invoke.e.invoke"
        ) as invoke:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=self.headers,
                json=BODY,
            )
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()["error"]["code"], "CAPABILITY_UNAVAILABLE")
        invoke.assert_not_called()

    def _assert_http_execution_error(self, code: str, status: int):
        with patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")), patch(
            "app.fg_service_invoke.get_completed", return_value=None
        ), patch(
            "app.fg_service_invoke.digest_conflict", return_value=False
        ), patch(
            "app.fg_service_invoke.e.detail", return_value=FG_REPLENISHMENT_GAP_V11
        ), patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "status": "PUBLISHED",
            }],
        ), patch(
            "app.fg_service_invoke.e.invoke",
            side_effect=DeError(code, "provider failure"),
        ) as invoke:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=self.headers,
                json=BODY,
            )
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(invoke.call_count, 1)

    def test_http_resource_limit_is_429(self):
        self._assert_http_execution_error("RESOURCE_LIMIT_EXCEEDED", 429)

    def test_http_execution_error_is_502(self):
        self._assert_http_execution_error("EXECUTION_ERROR", 502)

    def test_http_callback_timeout_is_504_without_invoke(self):
        def timeout_callback(url, **kwargs):
            raise httpx.ReadTimeout(
                "callback timeout",
                request=httpx.Request("POST", url),
            )

        with patch(
            "app.fg_api.httpx.post",
            side_effect=timeout_callback,
        ), patch("app.fg_service_invoke.e.invoke") as invoke:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=self.headers,
                json=BODY,
            )
        self.assertEqual(response.status_code, 504, response.text)
        self.assertEqual(response.json()["error"]["code"], "EXECUTION_TIMEOUT")
        self.assertTrue(response.json()["error"]["retryable"])
        invoke.assert_not_called()

    def test_http_callback_oversized_response_is_403_without_invoke(self):
        response = httpx.Response(
            200,
            content=b"x" * (fg_api.MAX_FG_CALLBACK_BYTES + 1),
            request=httpx.Request("POST", "http://callback.invalid"),
        )
        with patch(
            "app.fg_api.httpx.post",
            return_value=response,
        ), patch("app.fg_service_invoke.e.invoke") as invoke:
            result = self.client.post(
                "/internal/v1/service-executions",
                headers=self.headers,
                json=BODY,
            )
        self.assertEqual(result.status_code, 403, result.text)
        self.assertEqual(
            result.json()["error"]["code"],
            "AUTHORIZATION_DENIED",
        )
        invoke.assert_not_called()

    def test_cancel_idempotency_key_length_is_bounded(self):
        headers = {
            **self.headers,
            "X-Invocation-Purpose": "execution_cancel",
            "Idempotency-Key": "x" * 257,
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")):
            response = self.client.post(
                "/internal/v1/service-executions/svc_unknown/cancel",
                headers=headers,
                json={"reason": "user_stop"},
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

    def test_recovery_lookup_rejects_malformed_digest(self):
        headers = {
            **self.headers,
            "X-Invocation-Purpose": "execution_recovery",
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")):
            response = self.client.post(
                "/internal/v1/execution-requests/lookup",
                headers=headers,
                json={
                    "operation": "SERVICE_EXECUTION",
                    "idempotency_key": "key-1",
                    "request_digest": "sha256:aa",
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

    def test_recovery_lookup_rejects_non_string_async_task_id(self):
        headers = {
            **self.headers,
            "X-Invocation-Purpose": "execution_recovery",
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")):
            response = self.client.post(
                "/internal/v1/execution-requests/lookup",
                headers=headers,
                json={
                    "operation": "SERVICE_EXECUTION",
                    "idempotency_key": "key-1",
                    "request_digest": "sha256:" + "a" * 64,
                    "async_task_id": [],
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")

    def test_service_reference_requires_object_and_string_ids(self):
        bodies = (
            {"service_ref": [], "arguments": {}},
            {
                "service_ref": {"service_id": 1, "version": "v1.1"},
                "arguments": {},
            },
            {
                "service_ref": {"service_id": "replenishment-gap", "version": []},
                "arguments": {},
            },
        )
        with patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")), patch(
            "app.fg_service_invoke.e.invoke"
        ) as invoke:
            for body in bodies:
                with self.subTest(body=body):
                    response = self.client.post(
                        "/internal/v1/service-executions",
                        headers=self.headers,
                        json=body,
                    )
                    self.assertEqual(response.status_code, 400, response.text)
                    self.assertEqual(
                        response.json()["error"]["code"],
                        "INVALID_REQUEST",
                    )
        invoke.assert_not_called()

    def test_async_operation_must_be_string(self):
        headers = {**self.headers, "X-Invocation-Purpose": "application_turn"}
        with patch.dict(
            os.environ,
            {"DE_FG_ASYNC_TASKS": "1"},
            clear=False,
        ), patch("app.fg_api.httpx.post", side_effect=_callback("ALLOW")):
            response = self.client.post(
                "/internal/v1/async-tasks",
                headers=headers,
                json={
                    "operation": 123,
                    "service_ref": {
                        "service_id": "replenishment-gap",
                        "version": "v1.1",
                    },
                    "arguments": {
                        "order_id": "SO1002",
                        "target_quantity": 350,
                    },
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")


if __name__ == "__main__":
    unittest.main()
