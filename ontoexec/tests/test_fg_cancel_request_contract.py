"""Cancellation requires a bounded reason and accepts the current Go trace pair."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from jsonschema import Draft202012Validator, FormatChecker, RefResolver
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, fg_cancel, fg_idempotency, fg_in_flight


HEADERS = {
    "Authorization": "Bearer cancel-contract-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "cancel-contract-1",
    "X-Invocation-Purpose": "execution_cancel",
    "Idempotency-Key": "cancel-contract-key",
}
PRINCIPAL = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
}
ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads(
    (ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8")
)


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


class CancelRequestContractTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.completion_data = patch.object(
            fg_idempotency,
            "DATA_DIR",
            Path(self.temporary.name),
        )
        self.completion_data.start()
        self.cancel_data = patch.object(
            fg_cancel,
            "DATA_DIR",
            Path(self.temporary.name),
        )
        self.cancel_data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "cancel-contract-token",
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
        self.cancel_data.stop()
        self.completion_data.stop()
        self.data.stop()
        self.temporary.cleanup()

    def assert_cancel_schema(self, body):
        errors = list(
            Draft202012Validator(
                SPEC["components"]["schemas"]["CancelResponse"],
                resolver=RefResolver.from_schema(SPEC),
                format_checker=FormatChecker(),
            ).iter_errors(body)
        )
        self.assertEqual(errors, [], [error.message for error in errors])

    def test_invalid_reason_and_unknown_fields_are_rejected_before_lookup(self):
        invalid_bodies = (
            None,
            {},
            {"reason": ""},
            {"reason": 1},
            {"reason": "x" * 257},
            {"reason": "user_stop", "session_id": 1},
            {"reason": "user_stop", "message_id": "x" * 129},
            {"reason": "user_stop", "unknown": True},
        )
        for path in (
            "/internal/v1/executions/exe_unknown/cancel",
            "/internal/v1/service-executions/svc_unknown/cancel",
        ):
            for body in invalid_bodies:
                calls = []
                with self.subTest(path=path, body=body), patch(
                    "app.fg_api.httpx.post", side_effect=_callback(calls)
                ):
                    kwargs = {"headers": HEADERS}
                    if body is not None:
                        kwargs["json"] = body
                    response = self.client.post(path, **kwargs)
                self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(
                    response.json()["error"]["code"], "INVALID_REQUEST"
                )
                self.assertEqual(
                    set(response.json()["error"]),
                    {"code", "message", "retryable"},
                )
                self.assertTrue(
                    any(url.endswith("identity/introspect") for url in calls)
                )
                self.assertFalse(
                    any(url.endswith("authorization/check") for url in calls)
                )

    def test_formal_reason_and_current_go_payload_pass_validation(self):
        for body in (
            {"reason": "user_stop"},
            {
                "reason": "user_stop",
                "session_id": "session-1",
                "message_id": "message-1",
            },
        ):
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post", side_effect=_callback(calls)
            ):
                response = self.client.post(
                    "/internal/v1/executions/exe_unknown/cancel",
                    headers=HEADERS,
                    json=body,
                )
            self.assertEqual(response.status_code, 404, response.text)
            self.assertEqual(
                response.json()["error"]["code"], "ASSET_UNAVAILABLE"
            )
            self.assertEqual(
                set(response.json()["error"]),
                {"code", "message", "retryable"},
            )

    def test_current_go_trace_fields_must_be_provided_as_a_pair(self):
        for body in (
            {"reason": "user_stop", "session_id": "session-1"},
            {"reason": "user_stop", "message_id": "message-1"},
        ):
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post",
                side_effect=_callback(calls),
            ):
                response = self.client.post(
                    "/internal/v1/executions/exe_unknown/cancel",
                    headers=HEADERS,
                    json=body,
                )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["error"]["code"],
                "INVALID_REQUEST",
            )
            self.assertTrue(
                any(url.endswith("identity/introspect") for url in calls)
            )
            self.assertFalse(
                any(url.endswith("authorization/check") for url in calls)
            )

    def test_request_id_is_required_before_cancel_processing(self):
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
            ):
                response = self.client.post(
                    "/internal/v1/executions/exe_unknown/cancel",
                    headers=headers,
                    json={"reason": "user_stop"},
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

    def test_completed_and_running_cancel_use_formal_response_schema(self):
        fg_idempotency.save_completed(
            "42:app1:u1",
            "SERVICE_EXECUTION",
            "done-key",
            "sha256:" + "a" * 64,
            {"status": "SUCCESS"},
            execution_id="exe_cancel_done",
            service_execution_id="svc_cancel_done",
            principal=PRINCIPAL,
            resource={
                "type": "SERVICE",
                "id": "svc-1",
                "actions": ["service.invoke"],
            },
        )
        with patch("app.fg_api.httpx.post", side_effect=_callback([])):
            completed = self.client.post(
                "/internal/v1/service-executions/svc_cancel_done/cancel",
                headers={**HEADERS, "Idempotency-Key": "done-cancel"},
                json={"reason": "user_stop"},
            )
            with fg_in_flight.service_execution_in_flight(
                "svc_cancel_running",
                principal=PRINCIPAL,
                resource={
                    "type": "SERVICE",
                    "id": "svc-1",
                    "actions": ["service.invoke"],
                },
            ):
                running = self.client.post(
                    "/internal/v1/service-executions/svc_cancel_running/cancel",
                    headers={**HEADERS, "Idempotency-Key": "running-cancel"},
                    json={"reason": "user_stop"},
                )

        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(completed.json()["status"], "ALREADY_TERMINAL")
        self.assertRegex(
            completed.json()["cancel_request_id"],
            r"^cancel_[0-9a-f]{32}$",
        )
        self.assert_cancel_schema(completed.json())
        self.assertEqual(running.status_code, 200, running.text)
        self.assertEqual(running.json()["status"], "ACCEPTED")
        self.assertRegex(
            running.json()["cancel_request_id"],
            r"^cancel_[0-9a-f]{32}$",
        )
        self.assertNotIn("downstream_abort_signaled", running.json())
        self.assert_cancel_schema(running.json())

    def test_legacy_cancel_cache_is_projected_to_formal_schema(self):
        fg_idempotency.save_completed(
            "42:app1:u1",
            "DIRECT_EXECUTION",
            "legacy-key",
            "sha256:" + "b" * 64,
            {"status": "SUCCESS"},
            execution_id="exe_cancel_legacy",
            principal=PRINCIPAL,
            resource={
                "type": "ASSET",
                "id": "rule-1",
                "actions": ["execution.invoke"],
            },
        )
        scoped_key = fg_cancel.cancel_replay_key(
            PRINCIPAL,
            "DIRECT_EXECUTION",
            HEADERS["Idempotency-Key"],
        )
        fg_cancel.record(
            scoped_key,
            {
                "cancel_request_id": "cancel_legacy",
                "target_id": "exe_cancel_legacy",
                "status": "NO_OP_ALREADY_COMPLETED",
                "message": "legacy",
                "downstream_abort_signaled": True,
            },
        )
        with patch("app.fg_api.httpx.post", side_effect=_callback([])):
            response = self.client.post(
                "/internal/v1/executions/exe_cancel_legacy/cancel",
                headers=HEADERS,
                json={"reason": "user_stop"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "ALREADY_TERMINAL")
        self.assertNotIn("downstream_abort_signaled", response.json())
        self.assert_cancel_schema(response.json())

    def test_unexpected_cancel_exception_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api._cancel_handler",
            side_effect=RuntimeError("private cancel failure"),
        ):
            response = self.client.post(
                "/internal/v1/executions/exe_unknown/cancel",
                headers={
                    **HEADERS,
                    "X-Request-ID": "cancel-unexpected-1",
                },
                json={"reason": "user_stop"},
            )

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "cancel-unexpected-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )


if __name__ == "__main__":
    unittest.main()
