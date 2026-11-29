"""Recovery lookup validates its core schema and documented compatibility fields."""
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

from app import config, fg_api, fg_idempotency


HEADERS = {
    "Authorization": "Bearer lookup-contract-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "lookup-contract-1",
    "X-Invocation-Purpose": "execution_recovery",
}
BODY = {
    "operation": "SERVICE_EXECUTION",
    "idempotency_key": "lookup-key",
    "request_digest": "sha256:" + "a" * 64,
}
ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))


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


class ExecutionLookupContractTests(unittest.TestCase):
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
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "lookup-contract-token",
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
        self.completion_data.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_core_fields_and_compatibility_hints_are_strictly_typed(self):
        invalid = []
        for field in ("operation", "idempotency_key", "request_digest"):
            body = dict(BODY)
            body.pop(field)
            invalid.append(body)
        invalid.extend(
            (
                {**BODY, "operation": "UNKNOWN"},
                {**BODY, "operation": 1},
                {**BODY, "idempotency_key": ""},
                {**BODY, "idempotency_key": 1},
                {**BODY, "idempotency_key": "x" * 257},
                {**BODY, "request_digest": "sha256:AA"},
                {**BODY, "request_digest": "sha256:" + "A" * 64},
                {**BODY, "request_digest": 1},
                {**BODY, "async_task_id": []},
                {**BODY, "async_task_id": "atask_bad"},
                {**BODY, "execution_id": 1},
                {**BODY, "execution_id": "x" * 129},
                {**BODY, "service_execution_id": []},
                {**BODY, "unknown": True},
            )
        )

        for body in invalid:
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post", side_effect=_callback(calls)
            ):
                response = self.client.post(
                    "/internal/v1/execution-requests/lookup",
                    headers=HEADERS,
                    json=body,
                )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["error"]["code"],
                "INVALID_REQUEST",
            )
            self.assertEqual(
                set(response.json()["error"]),
                {"code", "message", "retryable"},
            )
            self.assertTrue(any(url.endswith("identity/introspect") for url in calls))
            self.assertFalse(
                any(url.endswith("authorization/check") for url in calls)
            )

    def test_valid_core_and_documented_hints_keep_lookup_behavior(self):
        for body in (
            BODY,
            {
                **BODY,
                "execution_id": "exe-hint",
                "service_execution_id": "svc-hint",
            },
        ):
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post", side_effect=_callback(calls)
            ):
                response = self.client.post(
                    "/internal/v1/execution-requests/lookup",
                    headers=HEADERS,
                    json=body,
                )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["state"], "UNKNOWN")
            self.assertFalse(response.json()["safe_to_resubmit_same_key"])
            errors = list(
                Draft202012Validator(
                    SPEC["components"]["schemas"]["ExecutionLookupResponse"],
                    resolver=RefResolver.from_schema(SPEC),
                    format_checker=FormatChecker(),
                ).iter_errors(response.json())
            )
            self.assertEqual(errors, [], [error.message for error in errors])

    def test_request_id_is_required_before_lookup_processing(self):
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
                "app.fg_recovery.recover_completed",
            ) as recover:
                response = self.client.post(
                    "/internal/v1/execution-requests/lookup",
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
            recover.assert_not_called()

    def test_unexpected_lookup_exception_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_recovery.recover_completed",
            side_effect=RuntimeError("private lookup failure"),
        ):
            response = self.client.post(
                "/internal/v1/execution-requests/lookup",
                headers={
                    **HEADERS,
                    "X-Request-ID": "lookup-unexpected-1",
                },
                json=BODY,
            )
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "lookup-unexpected-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )


if __name__ == "__main__":
    unittest.main()
