"""FGX-09 returns a current-authorized ServiceExecutionResponse by ID."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from jsonschema import Draft202012Validator, FormatChecker, RefResolver
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, fg_idempotency, fg_service_invoke


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
SCHEMA = SPEC["components"]["schemas"]["ServiceExecutionResponse"]
OWNER = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
}
RESOURCE = {
    "type": "SERVICE",
    "id": "replenishment-gap",
    "actions": ["service.invoke"],
}
SERVICE_EXECUTION_ID = "svc_lookup_1"
HEADERS = {
    "Authorization": "Bearer service-lookup-token",
    "X-Delegation-Token": "fixture",
    "X-Invocation-Purpose": "execution_recovery",
    "X-Request-ID": "service-lookup-request-1",
}


class ServiceExecutionLookupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary.name)
        self.config_data = patch.object(config, "DATA_DIR", self.data_dir)
        self.idempotency_data = patch.object(
            fg_idempotency,
            "DATA_DIR",
            self.data_dir,
        )
        self.config_data.start()
        self.idempotency_data.start()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "service-lookup-token",
                "DE_FG_URL": "http://service-lookup.invalid",
                "DE_FG_DOWNSTREAM": "rules",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox")
        self.flush.start()
        self.event_flush = patch("app.fg_events.flush_event_outbox")
        self.event_flush.start()
        self.client = TestClient(fg_api.app)
        self.principal = dict(OWNER)
        self.denied = set()
        self.calls = []

    def tearDown(self):
        self.client.close()
        self.event_flush.stop()
        self.flush.stop()
        self.env.stop()
        self.idempotency_data.stop()
        self.config_data.stop()
        self.temporary.cleanup()

    def callback(self, url, **kwargs):
        self.calls.append((url, kwargs.get("json") or {}))
        if url.endswith("identity/introspect"):
            payload = {
                "active": True,
                "principal_context": dict(self.principal),
            }
        else:
            action = (kwargs.get("json") or {}).get("action")
            payload = {
                "decision": "DENY" if action in self.denied else "ALLOW",
                "policy_revision": "service-lookup-v1",
            }
        return httpx.Response(
            200,
            json=payload,
            request=httpx.Request("POST", url),
        )

    def seed(self, *, status="SUCCESS", error=None, metadata=True):
        payload = {
            "status": status,
            "result": {"summary": "ok"} if status == "SUCCESS" else None,
            "step_executions": [
                {
                    "id": "gap-calculation",
                    "execution_id": "exe_lookup_1",
                    "status": "SUCCESS",
                    "error": None,
                }
            ],
            "evidence_refs": ["evd_lookup_1"],
            "error": error,
        }
        kwargs = {}
        if metadata:
            kwargs = {
                "service_ref": {
                    "service_id": "replenishment-gap",
                    "version": "v1.1",
                },
                "dependency_snapshot_ref": "snapshot_lookup_1",
            }
        fg_idempotency.save_completed(
            fg_idempotency.owner_key(OWNER),
            "SERVICE_EXECUTION",
            "lookup-idem",
            "sha256:" + "a" * 64,
            payload,
            execution_id="exe_lookup_1",
            service_execution_id=SERVICE_EXECUTION_ID,
            principal=OWNER,
            resource=RESOURCE,
            **kwargs,
        )

    def assert_contract(self, body):
        errors = list(
            Draft202012Validator(
                SCHEMA,
                resolver=RefResolver.from_schema(SPEC),
                format_checker=FormatChecker(),
            ).iter_errors(body)
        )
        self.assertEqual(errors, [], [error.message for error in errors])

    def get(self, headers=None):
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            return self.client.get(
                f"/internal/v1/service-executions/{SERVICE_EXECUTION_ID}",
                headers=headers or HEADERS,
            )

    def test_completed_service_execution_matches_formal_response(self):
        self.seed()
        response = self.get()

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        self.assertEqual(body["service_execution_id"], SERVICE_EXECUTION_ID)
        self.assertEqual(body["service_ref"]["version"], "v1.1")
        self.assertEqual(body["dependency_snapshot_ref"], "snapshot_lookup_1")
        self.assertEqual(
            body["step_executions"],
            [
                {
                    "step_id": "gap-calculation",
                    "execution_id": "exe_lookup_1",
                    "status": "SUCCESS",
                }
            ],
        )
        self.assertNotIn("evidence_refs", body)
        self.assertTrue(
            any(url.endswith("authorization/check") for url, _ in self.calls)
        )

    def test_owner_and_current_authorization_are_rechecked(self):
        self.seed()
        self.principal["actor_user_id"] = "other-user"
        foreign = self.get()
        self.principal.update(OWNER)
        self.denied.add("service.invoke")
        denied = self.get()

        self.assertEqual(foreign.status_code, 404, foreign.text)
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(denied.json()["error"]["code"], "AUTHORIZATION_DENIED")
        self.assertNotIn("result", denied.json())

    def test_legacy_record_without_summary_metadata_is_not_inferred(self):
        self.seed(metadata=False)
        response = self.get()

        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(
            response.json()["error"]["code"],
            "REFERENCE_NOT_READY",
        )
        self.assertNotIn("result", response.json())

    def test_failed_result_projects_only_contract_error_fields(self):
        self.seed(
            status="FAILED",
            error={
                "code": "EXECUTION_ERROR",
                "message": "controlled failure",
                "retryable": True,
                "stage": "D2",
                "detail": {"private": "not returned"},
            },
        )
        response = self.get()

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        self.assertEqual(
            body["error"],
            {
                "code": "EXECUTION_ERROR",
                "message": "controlled failure",
                "retryable": True,
            },
        )
        self.assertNotIn("detail", body["error"])

    def test_partial_result_has_required_reason(self):
        self.seed(
            status="PARTIAL",
            error={
                "code": "EXECUTION_ERROR",
                "message": "one step failed",
                "retryable": False,
            },
        )
        response = self.get()

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        self.assertEqual(body["status"], "PARTIAL")
        self.assertEqual(body["partial_reason"], "one step failed")

    def test_request_id_is_required(self):
        self.seed()
        response = self.get({
            key: value
            for key, value in HEADERS.items()
            if key != "X-Request-ID"
        })

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")
        self.assertEqual(
            set(response.json()["error"]),
            {"code", "message", "retryable"},
        )
        self.assertNotIn("detail", response.json()["error"])

    def test_unexpected_lookup_exception_uses_safe_internal_error(self):
        self.seed()
        with patch(
            "app.fg_api.httpx.post",
            side_effect=self.callback,
        ), patch(
            "app.fg_service_lookup.project_service_execution",
            side_effect=RuntimeError("private lookup failure"),
        ):
            response = self.client.get(
                f"/internal/v1/service-executions/{SERVICE_EXECUTION_ID}",
                headers={
                    **HEADERS,
                    "X-Request-ID": "service-lookup-unexpected-1",
                },
            )

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "service-lookup-unexpected-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )

    def test_service_execution_persists_metadata_for_the_get_route(self):
        auth = SimpleNamespace(
            principal=dict(OWNER),
            headers={},
            check=Mock(),
            native_principal=lambda: {
                "user_id": "u1",
                "application_id": "app1",
                "client_type": "AGENT",
            },
        )
        body = {
            "service_ref": {
                "service_id": "replenishment-gap",
                "version": "v1.1",
            },
            "channel": "INTERNAL_APPLICATION",
            "arguments": {"order_id": "SO1002", "target_quantity": 350},
            "correlation_context": {
                "turn_id": "service-lookup-turn",
                "application_release_id": "service-lookup-release",
                "assistant_message_id": "service-lookup-message",
                "tool_call_id": "service-lookup-tool",
            },
        }
        invocation = {
            "status": "SUCCESS",
            "data": {"summary": "ok"},
            "steps": [
                {
                    "id": "gap-calculation",
                    "execution_id": "exe_actual_lookup",
                    "status": "SUCCESS",
                }
            ],
            "evidence_refs": ["evd_actual_lookup"],
            "error": None,
            "service": {
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "dep_snapshot": {
                    "assets": ["chip-gap-metric"],
                    "capabilities": ["BASIC_RULE"],
                },
            },
        }
        with patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[
                {
                    "service_id": "replenishment-gap",
                    "version": "v1.1",
                    "status": "PUBLISHED",
                }
            ],
        ), patch(
            "app.fg_service_invoke.e.detail",
            return_value={},
        ), patch(
            "app.fg_service_invoke.e.invoke",
            return_value=invocation,
        ), patch(
            "app.fg_service_invoke.get_completed",
            return_value=None,
        ), patch(
            "app.fg_service_invoke.digest_conflict",
            return_value=False,
        ), patch(
            "app.fg_in_flight.service_execution_in_flight",
            return_value=nullcontext(),
        ), patch(
            "app.fg_events.deliver_service_completion_events",
        ):
            payload = fg_service_invoke.execute_service_execution(
                auth,
                "actual-lookup-key",
                body,
            )
            replay = fg_service_invoke.execute_service_execution(
                auth,
                "actual-lookup-key",
                body,
            )

        self.assert_contract(payload)
        self.assertEqual(replay, payload)
        self.assertNotIn("evidence_refs", payload)
        self.assertEqual(payload["status"], "SUCCESS")
        target_id = fg_idempotency.service_execution_id_for(
            OWNER,
            "actual-lookup-key",
        )
        row = fg_idempotency.execution_record_by_id(target_id)
        self.assertEqual(
            row["service_ref"],
            {"service_id": "replenishment-gap", "version": "v1.1"},
        )
        self.assertEqual(
            row["dependency_snapshot_ref"],
            fg_service_invoke.dependency_snapshot_ref(invocation),
        )

        with patch(
            "app.fg_api.httpx.post",
            side_effect=self.callback,
        ):
            response = self.client.get(
                f"/internal/v1/service-executions/{target_id}",
                headers=HEADERS,
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assert_contract(response.json())
        self.assertEqual(response.json()["result"], {"summary": "ok"})


if __name__ == "__main__":
    unittest.main()
