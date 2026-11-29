"""Direct SUCCESS stages stable completion events with its completed result."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import httpx
from jsonschema import Draft202012Validator, FormatChecker, RefResolver
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, fg_events, fg_idempotency


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
AUDIT_SCHEMA = SPEC["components"]["schemas"]["AuditEvent"]
USAGE_SCHEMA = SPEC["components"]["schemas"]["UsageEvent"]
RESOLVER = RefResolver.from_schema(SPEC)
FORMAT = FormatChecker()
PRINCIPAL = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
    "turn_id": "turn-direct-event",
}
HEADERS = {
    "Authorization": "Bearer direct-event-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "direct-event-request",
    "X-Invocation-Purpose": "application_turn",
    "Idempotency-Key": "direct-event-key",
}
BODY = {
    "capability_type": "BASIC_RULE",
    "target": {"asset_id": "chip-gap-metric"},
    "payload": {
        "rule_ref": "rule.fg.so1002_replenishment",
        "inputs": {"order_id": "SO1002", "target_quantity": 350},
    },
    "correlation_context": {
        "turn_id": "turn-direct-event",
        "application_release_id": "release-direct-event",
        "assistant_message_id": "message-direct-event",
        "tool_call_id": "tool-direct-event",
    },
}


def callback(url, **_kwargs):
    if url.endswith("identity/introspect"):
        body = {
            "active": True,
            "principal_context": PRINCIPAL,
        }
    else:
        body = {"decision": "ALLOW", "policy_revision": "p1"}
    return httpx.Response(200, json=body, request=httpx.Request("POST", url))


class _DirectEventCallbackHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        body = json.loads(raw)
        self.server.requests.append(
            {
                "path": self.path,
                "headers": {
                    key.lower(): value
                    for key, value in self.headers.items()
                },
                "body": body,
            }
        )
        if self.path.endswith("identity/introspect"):
            payload = {
                "active": True,
                "principal_context": PRINCIPAL,
            }
        elif self.path.endswith("authorization/check"):
            payload = {
                "decision": "ALLOW",
                "policy_revision": "direct-event-policy",
            }
        elif self.path.endswith(("audit-events", "usage-events")):
            payload = {
                "event_id": body["event_id"],
                "receipt_status": "ACCEPTED",
            }
        else:
            self._write(404, {"error": "not found"})
            return
        self._write(200, payload)

    def _write(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def log_message(self, *_):
        pass


class _DirectEventCallbackServer(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.requests = []


class DirectCompletionEventTests(unittest.TestCase):
    def setUp(self) -> None:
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
                "COGNARA_SERVICE_TOKEN": "direct-event-token",
                "DE_FG_URL": "http://callback.invalid",
                "DE_FG_DOWNSTREAM": "integrated",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.task = patch("app.fg_api.store.get_task", return_value=None)
        self.task.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self) -> None:
        self.client.close()
        self.task.stop()
        self.env.stop()
        self.completion_data.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_direct_events_match_frozen_contract(self) -> None:
        audit, usage = fg_events.direct_completion_events(
            PRINCIPAL,
            "chip-gap-metric",
            "exe-direct-event",
        )

        for schema, event in (
            (AUDIT_SCHEMA, audit),
            (USAGE_SCHEMA, usage),
        ):
            errors = list(
                Draft202012Validator(
                    schema,
                    resolver=RESOLVER,
                    format_checker=FORMAT,
                ).iter_errors(event)
            )
            self.assertEqual(errors, [], [error.message for error in errors])
        self.assertEqual(audit["event_id"], "audit-exe-direct-event")
        self.assertEqual(usage["event_id"], "usage-exe-direct-event")
        self.assertEqual(audit["event_type"], "execution.completed")
        self.assertEqual(audit["producer"], "D")
        self.assertEqual(usage["producer"], "D")
        self.assertEqual(
            audit["resource"],
            {"type": "EXECUTION", "id": "exe-direct-event"},
        )
        self.assertEqual(audit["correlation"]["execution_id"], "exe-direct-event")
        self.assertEqual(usage["execution_id"], "exe-direct-event")

    def test_optional_missing_turn_is_omitted_for_both_completion_kinds(self) -> None:
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        direct_audit, direct_usage = fg_events.direct_completion_events(
            principal,
            "chip-gap-metric",
            "exe-direct-no-turn",
        )
        service_audit, service_usage = fg_events.service_completion_events(
            principal,
            "replenishment-gap",
            "svc-no-turn",
            "exe-service-no-turn",
        )

        for schema, event in (
            (AUDIT_SCHEMA, direct_audit),
            (USAGE_SCHEMA, direct_usage),
            (AUDIT_SCHEMA, service_audit),
            (USAGE_SCHEMA, service_usage),
        ):
            errors = list(
                Draft202012Validator(
                    schema,
                    resolver=RESOLVER,
                    format_checker=FORMAT,
                ).iter_errors(event)
            )
            self.assertEqual(errors, [], [error.message for error in errors])
        self.assertNotIn("turn_id", direct_audit["correlation"])
        self.assertNotIn("turn_id", service_audit["correlation"])

    def test_completion_outcomes_follow_formal_result_status(self) -> None:
        expected = {
            "SUCCESS": "success",
            "EMPTY": "success",
            "PARTIAL": "partial",
            "FAILED": "failed",
        }
        for status, outcome in expected.items():
            audit, usage = fg_events.direct_completion_events(
                PRINCIPAL,
                "chip-gap-metric",
                "exe-outcome-" + status.lower(),
                status=status,
            )
            service_audit, service_usage = fg_events.service_completion_events(
                PRINCIPAL,
                "replenishment-gap",
                "svc-outcome-" + status.lower(),
                "exe-service-outcome-" + status.lower(),
                status=status,
            )
            self.assertEqual(audit["outcome"], outcome)
            self.assertEqual(service_audit["outcome"], outcome)
            self.assertEqual(usage["count"], 1)
            self.assertEqual(service_usage["count"], 1)
            for schema, event in (
                (AUDIT_SCHEMA, audit),
                (USAGE_SCHEMA, usage),
                (AUDIT_SCHEMA, service_audit),
                (USAGE_SCHEMA, service_usage),
            ):
                errors = list(
                    Draft202012Validator(
                        schema,
                        resolver=RESOLVER,
                        format_checker=FORMAT,
                    ).iter_errors(event)
                )
                self.assertEqual(
                    errors,
                    [],
                    [error.message for error in errors],
                )
        with self.assertRaises(ValueError):
            fg_events.direct_completion_events(
                PRINCIPAL,
                "chip-gap-metric",
                "exe-outcome-unknown",
                status="UNKNOWN",
            )

    def test_non_success_results_stage_typed_outcomes_before_delivery(self) -> None:
        cases = [
            ("EMPTY", None, None, "success"),
            (
                "PARTIAL",
                {"summary": "partial"},
                {
                    "code": "EXECUTION_TIMEOUT",
                    "message": "step two timed out",
                    "retryable": True,
                },
                "partial",
            ),
            (
                "FAILED",
                None,
                {
                    "code": "EXECUTION_ERROR",
                    "message": "rule failed",
                    "retryable": False,
                },
                "failed",
            ),
        ]
        for status, value, error, outcome in cases:
            with self.subTest(status=status):
                result = {
                    "task_id": "direct-event-" + status.lower(),
                    "execution_id": "exe-direct-" + status.lower(),
                    "status": status,
                    "data": value,
                    "error": error,
                    "meta": {
                        "capability_type": "BASIC_RULE",
                        "capability_version": "1.0.0",
                        "asset_id": "chip-gap-metric",
                        "asset_version": "v1",
                        "duration_ms": 1,
                        "degraded": status != "SUCCESS",
                    },
                    "evidence_ref": "evd-direct-" + status.lower(),
                }
                with patch(
                    "app.fg_api.httpx.post",
                    side_effect=callback,
                ), patch(
                    "app.fg_api.d.handle",
                    return_value=(result, 200),
                ), patch(
                    "app.fg_api.deliver_staged_completion_events",
                ) as deliver:
                    response = self.client.post(
                        "/internal/v1/executions",
                        headers={
                            **HEADERS,
                            "Idempotency-Key": "direct-outcome-" + status.lower(),
                        },
                        json=BODY,
                    )

                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["status"], status)
                deliver.assert_called_once()
                batch = deliver.call_args.args[0]
                self.assertEqual(
                    [(kind, event["event_id"]) for kind, event in batch],
                    [
                        (
                            "audit-events",
                            "audit-exe-direct-" + status.lower(),
                        ),
                        (
                            "usage-events",
                            "usage-exe-direct-" + status.lower(),
                        ),
                    ],
                )
                self.assertEqual(batch[0][1]["outcome"], outcome)

    def test_success_stages_pair_before_delivery_and_replay_does_not_repeat(self) -> None:
        result = {
            "task_id": "direct-event-task",
            "execution_id": "exe-direct-event",
            "status": "SUCCESS",
            "data": {"value": 7},
            "error": None,
            "meta": {
                "capability_type": "BASIC_RULE",
                "capability_version": "1.0.0",
                "asset_id": "chip-gap-metric",
                "asset_version": "v1",
                "duration_ms": 1,
                "degraded": False,
            },
            "evidence_ref": "evd-direct-event",
        }
        with patch("app.fg_api.httpx.post", side_effect=callback), patch(
            "app.fg_api.d.handle",
            return_value=(result, 200),
        ), patch(
            "app.fg_api.deliver_staged_completion_events",
        ) as deliver:
            first = self.client.post(
                "/internal/v1/executions",
                headers=HEADERS,
                json=BODY,
            )
            replay = self.client.post(
                "/internal/v1/executions",
                headers=HEADERS,
                json=BODY,
            )

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(first.json(), replay.json())
        deliver.assert_called_once()
        batch = deliver.call_args.args[0]
        self.assertEqual(
            [(kind, event["event_id"]) for kind, event in batch],
            [
                ("audit-events", "audit-exe-direct-event"),
                ("usage-events", "usage-exe-direct-event"),
            ],
        )
        self.assertEqual(fg_idempotency.pending_completion_events(), [])
        self.assertEqual(fg_events._load_outbox(), [])

    def test_completion_save_failure_sends_no_event(self) -> None:
        result = {
            "task_id": "direct-event-fail",
            "execution_id": "exe-direct-event-fail",
            "status": "SUCCESS",
            "data": {"value": 7},
            "error": None,
            "meta": {
                "capability_type": "BASIC_RULE",
                "capability_version": "1.0.0",
                "asset_id": "chip-gap-metric",
                "asset_version": "v1",
                "duration_ms": 1,
                "degraded": False,
            },
            "evidence_ref": "evd-direct-event-fail",
        }
        with patch("app.fg_api.httpx.post", side_effect=callback), patch(
            "app.fg_api.d.handle",
            return_value=(result, 200),
        ), patch(
            "app.fg_api.save_completed",
            side_effect=OSError("completion disk full"),
        ), patch(
            "app.fg_api.deliver_staged_completion_events",
        ) as deliver:
            response = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "direct-event-key-save-fail",
                },
                json=BODY,
            )

        self.assertEqual(response.status_code, 500)
        deliver.assert_not_called()
        self.assertEqual(fg_idempotency.pending_completion_events(), [])
        self.assertEqual(fg_events._load_outbox(), [])

    def test_success_pair_is_delivered_over_real_tcp_and_acknowledged(self) -> None:
        server = _DirectEventCallbackServer(
            ("127.0.0.1", 0),
            _DirectEventCallbackHandler,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        result = {
            "task_id": "direct-event-tcp",
            "execution_id": "exe-direct-event-tcp",
            "status": "SUCCESS",
            "data": {"value": 7},
            "error": None,
            "meta": {
                "capability_type": "BASIC_RULE",
                "capability_version": "1.0.0",
                "asset_id": "chip-gap-metric",
                "asset_version": "v1",
                "duration_ms": 1,
                "degraded": False,
            },
            "evidence_ref": "evd-direct-event-tcp",
        }
        try:
            with patch.dict(
                os.environ,
                {
                    "DE_FG_URL": base,
                    "NO_PROXY": "127.0.0.1,localhost",
                },
                clear=False,
            ), patch(
                "app.fg_api.d.handle",
                return_value=(result, 200),
            ):
                response = self.client.post(
                    "/internal/v1/executions",
                    headers={
                        **HEADERS,
                        "Idempotency-Key": "direct-event-key-tcp",
                    },
                    json=BODY,
                )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(response.status_code, 200, response.text)
        event_requests = [
            request
            for request in server.requests
            if request["path"].endswith(("audit-events", "usage-events"))
        ]
        self.assertEqual(
            [request["path"] for request in event_requests],
            ["/internal/v1/audit-events", "/internal/v1/usage-events"],
        )
        self.assertEqual(
            [request["body"]["event_id"] for request in event_requests],
            ["audit-exe-direct-event-tcp", "usage-exe-direct-event-tcp"],
        )
        for request in event_requests:
            headers = request["headers"]
            self.assertEqual(
                headers["authorization"],
                "Bearer direct-event-token",
            )
            self.assertEqual(
                headers["idempotency-key"],
                request["body"]["event_id"],
            )
            self.assertRegex(
                headers["x-request-id"],
                r"^event_[0-9a-f]{32}$",
            )
            self.assertNotIn("x-delegation-token", headers)
        self.assertEqual(fg_idempotency.pending_completion_events(), [])
        self.assertEqual(fg_events._load_outbox(), [])


if __name__ == "__main__":
    unittest.main()
