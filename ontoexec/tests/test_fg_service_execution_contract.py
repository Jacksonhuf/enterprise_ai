"""Service-execution HTTP requests follow the frozen v0.3 request schema."""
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


HEADERS = {
    "Authorization": "Bearer execution-contract-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "service-execution-contract-1",
    "X-Invocation-Purpose": "application_turn",
    "Idempotency-Key": "execution-contract-key",
}
BODY = {
    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
    "channel": "INTERNAL_APPLICATION",
    "arguments": {"order_id": "SO1002", "target_quantity": 350},
    "correlation_context": {
        "turn_id": "turn-1",
        "application_release_id": "release-1",
        "assistant_message_id": "message-1",
        "tool_call_id": "tool-1",
    },
}


def _callback(calls):
    def callback(url, **kwargs):
        calls.append(url)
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
            body = {"decision": "ALLOW", "policy_revision": "p1"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    return callback


class ServiceExecutionContractTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "execution-contract-token",
                "DE_FG_URL": "http://callback.invalid",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox", return_value=None)
        self.flush.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.flush.stop()
        self.env.stop()
        self.data.stop()
        self.temporary.cleanup()

    def _post(self, body):
        calls = []
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)), patch(
            "app.fg_service_invoke.execute_service_execution"
        ) as execute:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=HEADERS,
                json=body,
            )
        return response, calls, execute

    def test_required_fields_and_types_are_enforced_before_execution(self):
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
                {**BODY, "service_ref": {"service_id": 1, "version": "v1.1"}},
                {
                    **BODY,
                    "service_ref": {"service_id": "x" * 129, "version": "v1.1"},
                },
                {
                    **BODY,
                    "correlation_context": {"turn_id": "turn-1"},
                },
                {
                    **BODY,
                    "correlation_context": {
                        **BODY["correlation_context"],
                        "tool_call_id": 1,
                    },
                },
                {
                    **BODY,
                    "correlation_context": {
                        **BODY["correlation_context"],
                        "unknown": "value",
                    },
                },
                {**BODY, "unknown": True},
            )
        )

        for body in invalid_cases:
            with self.subTest(body=body):
                response, calls, execute = self._post(body)
                self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(
                    response.json()["error"]["code"], "INVALID_REQUEST"
                )
                self.assertTrue(
                    any(url.endswith("identity/introspect") for url in calls)
                )
                self.assertFalse(
                    any(url.endswith("authorization/check") for url in calls)
                )
                execute.assert_not_called()

    def test_request_id_is_required_before_service_execution(self):
        invalid_headers = []
        headers = dict(HEADERS)
        headers.pop("X-Request-ID")
        invalid_headers.append(headers)
        invalid_headers.append({**HEADERS, "X-Request-ID": "bad id!"})
        invalid_headers.append({**HEADERS, "X-Request-ID": "x" * 129})

        for headers in invalid_headers:
            calls = []
            with self.subTest(headers=headers), patch(
                "app.fg_api.httpx.post",
                side_effect=_callback(calls),
            ), patch(
                "app.fg_service_invoke.execute_service_execution"
            ) as execute:
                response = self.client.post(
                    "/internal/v1/service-executions",
                    headers=headers,
                    json=BODY,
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
            execute.assert_not_called()

    def test_valid_request_reaches_the_service_execution_facade_unchanged(self):
        body = {
            **BODY,
            "plan": {"plan_id": "plan-1", "revision": 2},
            "step": {"step_id": "step-service", "index": 3},
            "correlation_context": {
                **BODY["correlation_context"],
                "plan_step_key": "service-step",
            },
        }
        calls = []
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)), patch(
            "app.fg_service_invoke.execute_service_execution",
            return_value={"status": "SUCCESS"},
        ) as execute:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=HEADERS,
                json=body,
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"status": "SUCCESS"})
        execute.assert_called_once()
        self.assertEqual(execute.call_args.args[1], HEADERS["Idempotency-Key"])
        self.assertEqual(execute.call_args.args[2], body)

    def test_plan_correlation_shape_is_strict(self):
        invalid_cases = (
            {**BODY, "plan": {"revision": 1}},
            {**BODY, "plan": {"plan_id": "plan-1", "revision": 0}},
            {**BODY, "step": {"index": 1}},
            {**BODY, "step": {"step_id": "step-1", "index": 0}},
            {
                **BODY,
                "correlation_context": {
                    **BODY["correlation_context"],
                    "plan_step_key": "bad key",
                },
            },
        )
        for body in invalid_cases:
            with self.subTest(body=body):
                response, _, execute = self._post(body)
                self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(
                    response.json()["error"]["code"], "INVALID_REQUEST"
                )
                execute.assert_not_called()

    def test_protocol_error_uses_frozen_error_envelope(self):
        calls = []
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
            response = self.client.post(
                "/internal/v1/service-executions",
                headers={
                    **HEADERS,
                    "X-Request-ID": "service-error-request-1",
                },
                json={
                    key: value
                    for key, value in BODY.items()
                    if key != "service_ref"
                },
            )

        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.headers["X-Request-ID"], "service-error-request-1")
        self.assertEqual(
            response.json(),
            {
                "request_id": "service-error-request-1",
                "error": {
                    "code": "INVALID_REQUEST",
                    "message": response.json()["error"]["message"],
                    "retryable": False,
                },
            },
        )
        self.assertTrue(
            any(url.endswith("identity/introspect") for url in calls)
        )
        self.assertFalse(
            any(url.endswith("authorization/check") for url in calls)
        )

    def test_unexpected_execution_exception_uses_safe_internal_error(self):
        calls = []
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback(calls),
        ), patch(
            "app.fg_service_invoke.execute_service_execution",
            side_effect=RuntimeError("private service failure"),
        ):
            response = self.client.post(
                "/internal/v1/service-executions",
                headers={
                    **HEADERS,
                    "X-Request-ID": "service-unexpected-request-1",
                },
                json=BODY,
            )

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "service-unexpected-request-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )

    def test_correlation_mismatch_is_denied_before_service_execution(self):
        calls = []

        def callback(url, **kwargs):
            calls.append(url)
            if url.endswith("identity/introspect"):
                payload = {
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                        "application_release_id": "trusted-release",
                        "turn_id": "trusted-turn",
                    },
                }
            else:
                payload = {"decision": "ALLOW", "policy_revision": "p1"}
            return httpx.Response(
                200,
                json=payload,
                request=httpx.Request("POST", url),
            )

        with patch(
            "app.fg_api.httpx.post",
            side_effect=callback,
        ), patch("app.fg_service_invoke.e.invoke") as execute:
            response = self.client.post(
                "/internal/v1/service-executions",
                headers=HEADERS,
                json={
                    **BODY,
                    "correlation_context": {
                        **BODY["correlation_context"],
                        "turn_id": "forged-turn",
                    },
                },
            )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(
            response.json()["error"]["code"],
            "AUTHORIZATION_DENIED",
        )
        execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
