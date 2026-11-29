"""Reference validation requests follow the frozen v0.3 schema."""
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

from app import config, fg_api
from app.errors import DeError
from app.fg_support import validate_references


HEADERS = {
    "Authorization": "Bearer reference-contract-token",
    "X-Delegation-Token": "fixture",
    "X-Invocation-Purpose": "application_configuration",
    "X-Request-ID": "reference-request-1",
}
BODY = {
    "references": [
        {"kind": "ASSET", "id": "inventory-policy", "version": "v1"},
    ],
    "draft_revision": "draft-1",
    "purpose": "APPLICATION_RELEASE",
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


class _AuthStub:
    def __init__(self):
        self.calls = []

    def check(self, kind, resource_id, action):
        self.calls.append((kind, resource_id, action))
        return {"decision": "ALLOW", "policy_revision": "p1"}


class ReferenceValidationContractTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "reference-contract-token",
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

    def test_http_rejects_contract_violations_before_resource_checks(self):
        invalid_cases = []
        for field in ("references", "draft_revision", "purpose"):
            body = dict(BODY)
            body.pop(field)
            invalid_cases.append(body)

        invalid_cases.extend(
            (
                {**BODY, "references": []},
                {**BODY, "references": "ASSET"},
                {**BODY, "references": [None]},
                {**BODY, "references": [{"kind": "ASSET"}]},
                {**BODY, "references": [{"kind": "RULE", "id": "x", "version": "v1"}]},
                {
                    **BODY,
                    "references": [
                        {"kind": "ASSET", "id": 1, "version": "v1"}
                    ],
                },
                {
                    **BODY,
                    "references": [
                        {
                            "kind": "ASSET",
                            "id": "inventory-policy",
                            "version": "v1",
                            "unknown": True,
                        }
                    ],
                },
                {**BODY, "draft_revision": ""},
                {**BODY, "draft_revision": "x" * 129},
                {**BODY, "purpose": "APPLICATION_TURN"},
                {**BODY, "unknown": True},
                {**BODY, "references": [
                    {"kind": "ASSET", "id": "inventory-policy", "version": "v1"}
                ] * 101},
            )
        )

        for body in invalid_cases:
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post", side_effect=_callback(calls)
            ):
                response = self.client.post(
                    "/internal/v1/references/validate",
                    headers=HEADERS,
                    json=body,
                )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["error"]["code"], "INVALID_REQUEST"
            )
            self.assertEqual(
                set(response.json()["error"]),
                {"code", "message", "retryable"},
            )
            self.assertTrue(any(url.endswith("identity/introspect") for url in calls))
            self.assertFalse(
                any(url.endswith("authorization/check") for url in calls)
            )

    def test_direct_entry_validates_before_authorization(self):
        auth = _AuthStub()
        with self.assertRaises(DeError) as result:
            validate_references(auth, "ASSET", "draft-1", "APPLICATION_RELEASE")
        self.assertEqual(result.exception.code, "INVALID_REQUEST")
        self.assertEqual(auth.calls, [])

    def test_valid_http_request_keeps_existing_response(self):
        calls = []
        body = {
            **BODY,
            "references": [
                *BODY["references"],
                {"kind": "SERVICE", "id": "unknown-svc", "version": "9.9"},
            ],
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback(calls)):
            response = self.client.post(
                "/internal/v1/references/validate",
                headers=HEADERS,
                json=body,
            )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["status"], "BLOCKED")
        self.assertEqual(len(payload["items"]), 2)
        self.assertEqual(payload["items"][0]["status"], "VALID")
        self.assertEqual(
            payload["items"][1]["status"], "VERSION_INCOMPATIBLE"
        )
        errors = list(
            Draft202012Validator(
                SPEC["components"]["schemas"]["ReferenceValidationResponse"],
                resolver=RefResolver.from_schema(SPEC),
                format_checker=FormatChecker(),
            ).iter_errors(payload)
        )
        self.assertEqual(errors, [], [error.message for error in errors])

    def test_missing_request_id_uses_formal_error(self):
        headers = {
            key: value for key, value in HEADERS.items()
            if key != "X-Request-ID"
        }
        with patch("app.fg_api.httpx.post", side_effect=_callback([])):
            response = self.client.post(
                "/internal/v1/references/validate",
                headers=headers,
                json=BODY,
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(
            set(response.json()["error"]),
            {"code", "message", "retryable"},
        )

    def test_unexpected_reference_exception_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api.validate_references",
            side_effect=RuntimeError("private reference failure"),
        ):
            response = self.client.post(
                "/internal/v1/references/validate",
                headers={
                    **HEADERS,
                    "X-Request-ID": "reference-unexpected-1",
                },
                json=BODY,
            )
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "reference-unexpected-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )


if __name__ == "__main__":
    unittest.main()
