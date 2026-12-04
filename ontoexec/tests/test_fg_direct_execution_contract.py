"""Direct execution validates the current compatibility profile before dispatch."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, fg_idempotency, fg_in_flight
from app.fg_contract_validation import contract_validator
from app.errors import DeError
from app.fg_support import issue_context_receipt
from app.fg_support import EXECUTION_REQUEST_COMPAT


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
HEADERS = {
    "Authorization": "Bearer direct-contract-token",
    "X-Delegation-Token": "fixture",
    "X-Request-ID": "direct-contract-1",
    "X-Invocation-Purpose": "application_turn",
    "Idempotency-Key": "direct-contract-key",
}
BODY = {
    "capability_type": "BASIC_RULE",
    "target": {"asset_id": "chip-gap-metric"},
    "payload": {
        "rule_ref": "rule.fg.so1002_replenishment",
        "inputs": {"order_id": "SO1002", "target_quantity": 350},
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


class DirectExecutionContractTests(unittest.TestCase):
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
                "COGNARA_SERVICE_TOKEN": "direct-contract-token",
                "DE_FG_URL": "http://callback.invalid",
                "DE_FG_DOWNSTREAM": "integrated",
                "DE_DATA_DIR": self.temporary.name,
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox", return_value=None)
        self.flush.start()
        self.staged_delivery = patch(
            "app.fg_api.deliver_staged_completion_events",
        )
        self.staged_delivery_mock = self.staged_delivery.start()
        self.task = patch("app.fg_api.store.get_task", return_value=None)
        self.task.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.task.stop()
        self.staged_delivery.stop()
        self.flush.stop()
        self.env.stop()
        self.completion_data.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_relational_semantic_query_is_a_direct_execution_capability(self):
        EXECUTION_REQUEST_COMPAT.validate({
            "capability_type": "RELATIONAL_SEMANTIC_QUERY",
            "target": {"asset_id": "62c8b0ca15f840aca61cc627fd7fc2f6"},
            "payload": {
                "query_ir": {
                    "config": {
                        "key": {
                            "asset_id": "62c8b0ca15f840aca61cc627fd7fc2f6",
                            "mapping_id": "abc-val-chain",
                        },
                        "revision": 1,
                        "digest": "a" * 64,
                    },
                    "call_id": "call-direct-relational",
                    "query": {"object_item": "customer-order", "operation": "COUNT"},
                }
            },
        })

    def test_invalid_profile_is_rejected_before_authorization_and_dispatch(self):
        invalid = []
        for field in ("capability_type", "payload"):
            body = dict(BODY)
            body.pop(field)
            invalid.append(body)
        invalid.extend(
            (
                {**BODY, "capability_type": "UNKNOWN"},
                {**BODY, "capability_type": 1},
                {**BODY, "target": []},
                {**BODY, "target": {"asset_id": ""}},
                {**BODY, "target": {"asset_id": 1}},
                {**BODY, "target": {"asset_id": "x" * 129}},
                {**BODY, "target": {"asset_id": "asset-1", "unknown": True}},
                {**BODY, "asset_ref": {"asset_id": "asset-1"}},
                {**BODY, "payload": []},
                {**BODY, "payload": {"inputs": {}}},
                {
                    **BODY,
                    "payload": {
                        "rule_ref": "invalid-rule",
                        "inputs": {},
                    },
                },
                {
                    **BODY,
                    "payload": {
                        "rule_ref": "rule.fixture",
                        "inputs": {},
                        "unknown": True,
                    },
                },
                {
                    **BODY,
                    "payload": {
                        "rule_ref": "rule.fixture",
                        "inputs": {"nested": {}},
                    },
                },
                {
                    **BODY,
                    "payload": {
                        "rule_ref": "rule.fixture",
                        "inputs": {
                            f"key{index}": index
                            for index in range(65)
                        },
                    },
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {},
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {"parameters": {}, "unknown": True},
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {"parameters": {"nested": {}}},
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {"parameters": {}, "dimensions": "warehouse"},
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {"parameters": {}, "dimensions": [1]},
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {"parameters": {}, "filters": ["bad"]},
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {
                        "parameters": {},
                        "filters": [{"property": "plant", "operator": "eq"}],
                    },
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {
                        "parameters": {},
                        "filters": [
                            {
                                "property": "plant",
                                "operator": "contains",
                                "value": "P1",
                            }
                        ],
                    },
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {
                        "parameters": {},
                        "filters": [
                            {"property": "plant", "operator": "eq", "value": ["P1"]}
                        ],
                    },
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {
                        "parameters": {},
                        "filters": [
                            {"property": "plant", "operator": "in", "value": "P1"}
                        ],
                    },
                },
                {
                    **BODY,
                    "capability_type": "BASIC_METRIC",
                    "payload": {
                        "parameters": {},
                        "filters": [
                            {
                                "property": "plant",
                                "operator": "eq",
                                "value": "P1",
                                "unknown": True,
                            }
                        ],
                    },
                },
                {**BODY, "preconditions": []},
                {**BODY, "execution_options": []},
                {**BODY, "execution_options": {"limit": "10"}},
                {**BODY, "execution_options": {"timeout_ms": 1}},
                {**BODY, "execution_options": {"timeout_ms": 99}},
                {**BODY, "execution_options": {"timeout_ms": 0}},
                {**BODY, "correlation_context": []},
                {**BODY, "correlation_context": {"unknown": "value"}},
                {**BODY, "unknown": True},
            )
        )

        for body in invalid:
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post", side_effect=_callback(calls)
            ), patch("app.fg_api.d.handle") as handle:
                response = self.client.post(
                    "/internal/v1/executions",
                    headers=HEADERS,
                    json=body,
                )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["error"]["code"],
                "INVALID_REQUEST",
            )
            self.assertTrue(any(url.endswith("identity/introspect") for url in calls))
            self.assertFalse(
                any(url.endswith("authorization/check") for url in calls)
            )
            handle.assert_not_called()

    def test_valid_legacy_and_current_go_profiles_reach_dispatch(self):
        legacy = {key: value for key, value in BODY.items() if key != "target"}
        legacy["asset_ref"] = {"asset_id": "chip-gap-metric"}
        legacy["execution_options"] = {"limit": 10, "timeout_ms": 5000}
        legacy["correlation_context"] = {"request_id": "request-1"}
        valid_bodies = (
            BODY,
            legacy,
            {
                **BODY,
                "preconditions": {"context_receipt": "ctx-fixture"},
                "correlation_context": {
                    "turn_id": "turn-1",
                    "application_release_id": "release-1",
                    "assistant_message_id": "message-1",
                    "tool_call_id": "tool-1",
                },
            },
        )
        for index, body in enumerate(valid_bodies):
            calls = []
            with self.subTest(body=body), patch(
                "app.fg_api.httpx.post", side_effect=_callback(calls)
            ), patch(
                "app.fg_api.d.handle",
                return_value=(
                    {"status": "SUCCESS", "execution_id": "exe-contract"},
                    200,
                ),
            ) as handle:
                response = self.client.post(
                    "/internal/v1/executions",
                    headers={
                        **HEADERS,
                        "Idempotency-Key": f"direct-contract-{index}",
                    },
                    json=body,
                )
            self.assertEqual(response.status_code, 200, response.text)
            handle.assert_called_once()

    def test_success_response_is_formal_and_replay_keeps_the_shape(self):
        result = {
            "task_id": "fg-direct-formal",
            "execution_id": "exe-direct-formal",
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
            "evidence_ref": "evd-direct-formal",
        }
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api.d.handle",
            return_value=(result, 200),
        ) as handle:
            first = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "direct-formal-key",
                },
                json=BODY,
            )
            replay = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "direct-formal-key",
                },
                json=BODY,
            )

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(first.json(), replay.json())
        self.assertEqual(handle.call_count, 1)
        body = first.json()
        errors = list(
            contract_validator(SPEC, "ExecutionResponse").iter_errors(body)
        )
        self.assertEqual(errors, [], [error.message for error in errors])
        self.assertEqual(body["result"], {"value": 7})
        self.assertEqual(
            body["actual_dependencies"],
            [
                {
                    "type": "ASSET",
                    "id": "chip-gap-metric",
                    "version": "v1",
                }
            ],
        )
        self.assertEqual(
            body["evidence_ref"],
            {"execution_id": "exe-direct-formal"},
        )
        self.assertNotIn("data", body)
        self.assertNotIn("meta", body)

    def test_empty_result_emits_success_outcome_without_inventing_data(self):
        result = {
            "task_id": "fg-direct-empty",
            "execution_id": "exe-direct-empty",
            "status": "EMPTY",
            "data": None,
            "error": None,
            "meta": {
                "capability_type": "BASIC_RULE",
                "capability_version": "1.0.0",
                "asset_id": "chip-gap-metric",
                "asset_version": "v1",
                "duration_ms": 1,
                "degraded": False,
            },
            "evidence_ref": "evd-direct-empty",
        }
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api.d.handle",
            return_value=(result, 200),
        ):
            response = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "direct-empty-key",
                },
                json=BODY,
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "EMPTY")
        self.assertEqual(response.json()["result"], None)
        self.staged_delivery_mock.assert_called_once()
        batch = self.staged_delivery_mock.call_args.args[0]
        self.assertEqual(
            [kind for kind, _event in batch],
            ["audit-events", "usage-events"],
        )
        self.assertEqual(batch[0][1]["outcome"], "success")
        self.assertEqual(batch[1][1]["count"], 1)

    def test_cached_legacy_result_is_projected_without_dispatch(self):
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        fg_idempotency.save_completed(
            fg_idempotency.owner_key(principal),
            "DIRECT_EXECUTION",
            "cached-legacy-key",
            fg_idempotency.request_digest(BODY),
            {
                "status": "SUCCESS",
                "execution_id": "exe-cached-legacy",
                "data": {"value": 9},
            },
            execution_id="exe-cached-legacy",
            principal=principal,
            resource={
                "type": "ASSET",
                "id": "chip-gap-metric",
                "actions": ["execution.invoke"],
            },
        )
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch("app.fg_api.d.handle") as handle:
            response = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "cached-legacy-key",
                },
                json=BODY,
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["result"], {"value": 9})
        self.assertEqual(
            response.json()["evidence_ref"],
            {"execution_id": "exe-cached-legacy"},
        )
        handle.assert_not_called()

    def test_corrupt_cached_dependencies_or_evidence_fail_closed(self):
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        corrupt_results = (
            {
                "status": "SUCCESS",
                "execution_id": "exe-corrupt-deps",
                "data": {"value": 1},
                "actual_dependencies": ["not-a-dependency"],
            },
            {
                "status": "SUCCESS",
                "execution_id": "exe-corrupt-evidence",
                "data": {"value": 2},
                "evidence_ref": {"execution_id": "exe-other"},
            },
        )
        for index, result in enumerate(corrupt_results):
            key = f"corrupt-cached-{index}"
            with self.subTest(result=result):
                fg_idempotency.save_completed(
                    fg_idempotency.owner_key(principal),
                    "DIRECT_EXECUTION",
                    key,
                    fg_idempotency.request_digest(BODY),
                    result,
                    execution_id=result["execution_id"],
                    principal=principal,
                    resource={
                        "type": "ASSET",
                        "id": "chip-gap-metric",
                        "actions": ["execution.invoke"],
                    },
                )
                with patch(
                    "app.fg_api.httpx.post",
                    side_effect=_callback([]),
                ), patch("app.fg_api.d.handle") as handle:
                    response = self.client.post(
                        "/internal/v1/executions",
                        headers={
                            **HEADERS,
                            "Idempotency-Key": key,
                        },
                        json=BODY,
                    )
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(
                    response.json()["error"]["code"],
                    "REFERENCE_NOT_READY",
                )
                handle.assert_not_called()

    def test_idempotency_key_length_is_bounded_before_dispatch(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch("app.fg_api.d.handle") as handle:
            response = self.client.post(
                "/internal/v1/executions",
                headers={**HEADERS, "Idempotency-Key": "x" * 257},
                json=BODY,
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")
        handle.assert_not_called()

    def test_denied_direct_request_has_no_execution_journal(self):
        calls = []
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback(calls),
        ) as callback, patch("app.fg_api.d.handle") as handle:
            callback.side_effect = lambda url, **kwargs: httpx.Response(
                200,
                json=(
                    {
                        "active": True,
                        "principal_context": {
                            "tenant_id": "42",
                            "actor_user_id": "u1",
                            "application_id": "app1",
                        },
                    }
                    if url.endswith("identity/introspect")
                    else {"decision": "DENY", "policy_revision": "p1"}
                ),
                request=httpx.Request("POST", url),
            )
            response = self.client.post(
                "/internal/v1/executions",
                headers=HEADERS,
                json=BODY,
            )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(
            response.json()["error"]["code"],
            "AUTHORIZATION_DENIED",
        )
        handle.assert_not_called()
        self.assertFalse(fg_in_flight._path().exists())

    def test_direct_error_http_mapping_preserves_uncertain_claim(self):
        for code, status in (
            ("RESOURCE_LIMIT_EXCEEDED", 429),
            ("EXECUTION_ERROR", 502),
            ("EXECUTION_TIMEOUT", 504),
        ):
            key = f"direct-error-{code}"
            with self.subTest(code=code), patch(
                "app.fg_api.httpx.post",
                side_effect=_callback([]),
            ), patch(
                "app.fg_api.d.handle",
                side_effect=DeError(code, "provider failure"),
            ) as handle:
                response = self.client.post(
                    "/internal/v1/executions",
                    headers={**HEADERS, "Idempotency-Key": key},
                    json=BODY,
                )
                self.assertEqual(response.status_code, status, response.text)
                self.assertEqual(response.json()["error"]["code"], code)
                self.assertEqual(handle.call_count, 1)

                retry = self.client.post(
                    "/internal/v1/executions",
                    headers={**HEADERS, "Idempotency-Key": key},
                    json=BODY,
                )
                self.assertEqual(retry.status_code, 409, retry.text)
                self.assertEqual(
                    retry.json()["error"]["code"],
                    "VERSION_INCOMPATIBLE",
                )
                self.assertEqual(
                    set(retry.json()["error"]),
                    {"code", "message", "retryable"},
                )
                lookup = self.client.post(
                    "/internal/v1/execution-requests/lookup",
                    headers={
                        **HEADERS,
                        "X-Invocation-Purpose": "execution_recovery",
                        "Idempotency-Key": key,
                    },
                    json={
                        "operation": "DIRECT_EXECUTION",
                        "idempotency_key": key,
                        "request_digest": fg_idempotency.request_digest(BODY),
                    },
                )
                self.assertEqual(lookup.status_code, 200, lookup.text)
                self.assertEqual(lookup.json()["state"], "UNKNOWN")
                self.assertFalse(
                    lookup.json()["safe_to_resubmit_same_key"]
                )
                self.assertEqual(handle.call_count, 1)
            fg_in_flight._save({})

    def test_metric_requires_bound_execution_context_receipt(self):
        metric_body = {
            "capability_type": "BASIC_METRIC",
            "target": {"asset_id": "metric-1"},
            "payload": {"parameters": {}},
        }
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch("app.fg_api.d.handle") as handle:
            missing = self.client.post(
                "/internal/v1/executions",
                headers={**HEADERS, "Idempotency-Key": "metric-missing-receipt"},
                json=metric_body,
            )
        self.assertEqual(missing.status_code, 400, missing.text)
        self.assertEqual(missing.json()["error"]["code"], "INVALID_REQUEST")
        handle.assert_not_called()

        receipt = issue_context_receipt(
            {
                "tenant_id": "42",
                "actor_user_id": "u1",
                "application_id": "app1",
            },
            {"metric-1": "v1"},
            "EXECUTION_CONTEXT",
        )
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api.d.handle",
            return_value=(
                {"status": "SUCCESS", "execution_id": "metric-exec"},
                200,
            ),
        ) as handle:
            valid = self.client.post(
                "/internal/v1/executions",
                headers={**HEADERS, "Idempotency-Key": "metric-valid-receipt"},
                json={
                    **metric_body,
                    "preconditions": {"context_receipt": receipt},
                },
            )
        self.assertEqual(valid.status_code, 200, valid.text)
        handle.assert_called_once()

    def test_correlation_mismatch_is_denied_before_dispatch(self):
        def callback(url, **kwargs):
            payload = (
                {
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                        "application_release_id": "trusted-release",
                        "turn_id": "trusted-turn",
                    },
                }
                if url.endswith("identity/introspect")
                else {"decision": "ALLOW", "policy_revision": "p1"}
            )
            return httpx.Response(
                200,
                json=payload,
                request=httpx.Request("POST", url),
            )

        with patch(
            "app.fg_api.httpx.post",
            side_effect=callback,
        ), patch("app.fg_api.d.handle") as handle:
            response = self.client.post(
                "/internal/v1/executions",
                headers=HEADERS,
                json={
                    **BODY,
                    "correlation_context": {
                        "turn_id": "forged-turn",
                        "application_release_id": "trusted-release",
                        "assistant_message_id": "message-1",
                        "tool_call_id": "tool-1",
                    },
                },
            )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(
            response.json()["error"]["code"],
            "AUTHORIZATION_DENIED",
        )
        handle.assert_not_called()

    def test_max_rows_is_normalized_and_ambiguous_limit_is_rejected(self):
        captured = {}

        def execute(env):
            captured.update(env)
            return {"status": "SUCCESS", "execution_id": "max-rows-exec"}, 200

        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch("app.fg_api.d.handle", side_effect=execute):
            response = self.client.post(
                "/internal/v1/executions",
                headers={**HEADERS, "Idempotency-Key": "max-rows-key"},
                json={
                    **BODY,
                    "execution_options": {"max_rows": 1},
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(captured["execution_options"], {"limit": 1})

        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch("app.fg_api.d.handle") as handle:
            response = self.client.post(
                "/internal/v1/executions",
                headers={**HEADERS, "Idempotency-Key": "ambiguous-limit-key"},
                json={
                    **BODY,
                    "execution_options": {"max_rows": 1, "limit": 2},
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")
        handle.assert_not_called()

    def test_nonfinite_json_number_is_rejected_before_dispatch(self):
        raw = (
            '{"capability_type":"BASIC_RULE",'
            '"target":{"asset_id":"chip-gap-metric"},'
            '"payload":{"rule_ref":"rule.fixture","inputs":{"quantity":NaN}}}'
        )
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch("app.fg_api.d.handle") as handle:
            response = self.client.post(
                "/internal/v1/executions",
                content=raw,
                headers={
                    **HEADERS,
                    "Idempotency-Key": "nonfinite-json-key",
                    "Content-Type": "application/json",
                },
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json()["error"]["code"], "INVALID_REQUEST")
        self.assertEqual(
            set(response.json()["error"]),
            {"code", "message", "retryable"},
        )
        handle.assert_not_called()

    def test_request_id_is_required_before_execution_processing(self):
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
            ), patch("app.fg_api.d.handle") as handle:
                response = self.client.post(
                    "/internal/v1/executions",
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
            handle.assert_not_called()

    def test_d_handle_failed_result_uses_formal_error_envelope(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api.d.handle",
            return_value=(
                {
                    "status": "FAILED",
                    "error": {
                        "code": "EXECUTION_ERROR",
                        "message": "provider failed",
                        "retryable": True,
                        "stage": "D2",
                        "detail": {"private": "not returned"},
                    },
                },
                502,
            ),
        ):
            response = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "direct-failed-envelope",
                    "X-Request-ID": "direct-failed-request-1",
                },
                json=BODY,
            )

        self.assertEqual(response.status_code, 502, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "direct-failed-request-1",
                "error": {
                    "code": "EXECUTION_ERROR",
                    "message": "provider failed",
                    "retryable": True,
                },
            },
        )
    def test_unexpected_execution_exception_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=_callback([]),
        ), patch(
            "app.fg_api.d.handle",
            side_effect=RuntimeError("private execution failure"),
        ):
            response = self.client.post(
                "/internal/v1/executions",
                headers={
                    **HEADERS,
                    "Idempotency-Key": "direct-unexpected-error",
                    "X-Request-ID": "direct-unexpected-request-1",
                },
                json=BODY,
            )

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "direct-unexpected-request-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )
        owner = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        target = fg_idempotency.direct_request_id_for(
            owner,
            "direct-unexpected-error",
        )
        self.assertEqual(
            fg_in_flight.record_by_id(target)["state"],
            "UNCERTAIN",
        )
        fg_in_flight._save({})


if __name__ == "__main__":
    unittest.main()
