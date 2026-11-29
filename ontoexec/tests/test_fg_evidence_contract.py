"""FGX-08 returns a formal evidence projection and safe protocol errors."""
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

from app import config, fg_api, store


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
SCHEMA = SPEC["components"]["schemas"]["EvidenceResponse"]
EXECUTION_ID = "exe_evidence_contract"
PRINCIPAL = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
}


class EvidenceContractTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        data_dir = Path(self.temporary.name)
        self.data = patch.object(config, "DATA_DIR", data_dir)
        self.database = patch.object(
            config,
            "PLATFORM_DB",
            data_dir / "platform.db",
        )
        self.data.start()
        self.database.start()
        store.init()
        store.save_execution(
            {
                "execution_id": EXECUTION_ID,
                "task_id": "fg_evidence_task",
                "capability_type": "BASIC_RULE",
                "capability_version": "1.0.0",
                "status": "SUCCESS",
                "duration_ms": 1,
                "created_at": "2026-11-29T00:00:00+00:00",
            }
        )
        store.save_evidence(
            "evd_evidence_contract",
            EXECUTION_ID,
            {
                "asset": {"id": "chip-gap-metric", "version": "v1"},
                "steps": [{"step": "gap"}],
                "upstream": {
                    "source": "EXPLICIT_REQUEST_INPUT",
                    "package": "fixture",
                    "b1_class": "METRIC",
                },
                "rules_applied": ["rule.fixture"],
                "result_digest": "sha256:fixture",
                "redactions": [],
            },
            "2026-11-29T00:00:00+00:00",
        )
        store.save_task(
            "fg_evidence_task",
            {"principal_context": {"user_id": "u1", "application_id": "app1"}},
            "SUCCESS",
            EXECUTION_ID,
            "2026-11-29T00:00:00+00:00",
            None,
            None,
        )
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "evidence-contract-token",
                "DE_FG_URL": "http://evidence-contract.invalid",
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
        self.database.stop()
        self.data.stop()
        self.temporary.cleanup()

    def callback(self, url, **kwargs):
        if url.endswith("identity/introspect"):
            payload = {"active": True, "principal_context": dict(PRINCIPAL)}
        else:
            payload = {"decision": self.decision, "policy_revision": "evidence-v1"}
        return httpx.Response(
            200,
            json=payload,
            request=httpx.Request("POST", url),
        )

    def headers(self, request_id="evidence-request-1"):
        headers = {
            "Authorization": "Bearer evidence-contract-token",
            "X-Delegation-Token": "fixture",
            "X-Invocation-Purpose": "evidence_read",
        }
        if request_id is not None:
            headers["X-Request-ID"] = request_id
        return headers

    def test_evidence_projection_matches_formal_schema(self):
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            response = self.client.get(
                f"/internal/v1/executions/{EXECUTION_ID}/evidence",
                headers=self.headers(),
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        errors = list(
            Draft202012Validator(
                SCHEMA,
                resolver=RefResolver.from_schema(SPEC),
                format_checker=FormatChecker(),
            ).iter_errors(body)
        )
        self.assertEqual(errors, [], [error.message for error in errors])
        self.assertEqual(body["execution_id"], EXECUTION_ID)
        self.assertEqual(body["actual_dependencies"][0]["version"], "v1")

    def test_evidence_errors_use_formal_envelope(self):
        self.decision = "DENY"
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            denied = self.client.get(
                f"/internal/v1/executions/{EXECUTION_ID}/evidence",
                headers=self.headers("evidence-denied-1"),
            )

        self.decision = "ALLOW"
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            missing_request_id = self.client.get(
                f"/internal/v1/executions/{EXECUTION_ID}/evidence",
                headers=self.headers(None),
            )

        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(
            denied.json(),
            {
                "request_id": "evidence-denied-1",
                "error": {
                    "code": "AUTHORIZATION_DENIED",
                    "message": "F/G denied resource access",
                    "retryable": False,
                },
            },
        )
        self.assertEqual(missing_request_id.status_code, 400)
        self.assertEqual(
            missing_request_id.json()["error"]["code"],
            "INVALID_REQUEST",
        )
        self.assertEqual(
            set(missing_request_id.json()["error"]),
            {"code", "message", "retryable"},
        )

    def test_unexpected_evidence_exception_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=self.callback,
        ), patch(
            "app.fg_api.evidence_response",
            side_effect=RuntimeError("private evidence failure"),
        ):
            response = self.client.get(
                f"/internal/v1/executions/{EXECUTION_ID}/evidence",
                headers=self.headers("evidence-unexpected-1"),
            )

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "evidence-unexpected-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )


if __name__ == "__main__":
    unittest.main()
