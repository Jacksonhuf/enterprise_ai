"""FGX-04 success and error responses follow the frozen asset-context schemas."""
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

from app import config, fg_api, fg_context_receipt


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
SCHEMA = SPEC["components"]["schemas"]["AssetContextResponse"]
BODY = {
    "asset_refs": [{"asset_id": "chip-gap-metric"}],
    "level": "EXECUTION_CONTEXT",
}
HEADERS = {
    "Authorization": "Bearer asset-context-formal-token",
    "X-Delegation-Token": "fixture",
    "X-Invocation-Purpose": "application_turn",
    "X-Request-ID": "asset-context-formal-1",
}


class AssetContextFormalTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "asset-context-formal-token",
                "DE_FG_URL": "http://asset-context.invalid",
                "DE_FG_DOWNSTREAM": "rules",
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox")
        self.flush.start()
        self.client = TestClient(fg_api.app)
        self.decision = "ALLOW"

    def tearDown(self):
        self.client.close()
        self.flush.stop()
        self.env.stop()
        self.data.stop()
        self.temporary.cleanup()

    def callback(self, url, **kwargs):
        if url.endswith("identity/introspect"):
            payload = {
                "active": True,
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
            }
        else:
            payload = {
                "decision": self.decision,
                "policy_revision": "asset-context-v1",
            }
        return httpx.Response(
            200,
            json=payload,
            request=httpx.Request("POST", url),
        )

    def post(self, body=BODY, headers=HEADERS):
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            return self.client.post(
                "/internal/v1/assets/context",
                headers=headers,
                json=body,
            )

    def test_success_matches_formal_schema(self):
        response = self.post()

        self.assertEqual(response.status_code, 200, response.text)
        errors = list(
            Draft202012Validator(
                SCHEMA,
                resolver=RefResolver.from_schema(SPEC),
                format_checker=FormatChecker(),
            ).iter_errors(response.json())
        )
        self.assertEqual(errors, [], [error.message for error in errors])
        self.assertEqual(
            response.json()["items"][0]["execution_readiness"],
            "NOT_READY",
        )
        self.assertIn(
            response.json()["context_receipt"],
            fg_context_receipt._load(),
        )

    def test_denial_unknown_asset_and_missing_request_id_use_formal_errors(self):
        self.decision = "DENY"
        denied = self.post()
        self.decision = "ALLOW"
        unknown = self.post({
            **BODY,
            "asset_refs": [{"asset_id": "unknown-asset"}],
        })
        missing_request_id = self.post(
            headers={
                key: value
                for key, value in HEADERS.items()
                if key != "X-Request-ID"
            }
        )

        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(unknown.status_code, 404, unknown.text)
        self.assertEqual(missing_request_id.status_code, 400, missing_request_id.text)
        for response in (denied, unknown, missing_request_id):
            self.assertEqual(
                set(response.json()["error"]),
                {"code", "message", "retryable"},
            )
        self.assertEqual(fg_context_receipt._load(), {})

    def test_unexpected_receipt_failure_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.issue_context_receipt",
            side_effect=RuntimeError("private receipt failure"),
        ):
            response = self.post()

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json()["error"],
            {
                "code": "INTERNAL_ERROR",
                "message": "执行服务发生未预期异常",
                "retryable": True,
            },
        )


if __name__ == "__main__":
    unittest.main()
