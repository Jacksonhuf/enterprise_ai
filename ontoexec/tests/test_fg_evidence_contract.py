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
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, store
from app.fg_contract_validation import contract_validator


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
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
            {"principal_context": {"user_id": "u1", "tenant_id": "42",
                                            "application_id": "app1"}},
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
        self.flush_mock = self.flush.start()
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

    def test_evidence_reads_never_dispatch_pending_events(self):
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            for decision, status in (("ALLOW", 200), ("DENY", 403)):
                self.decision = decision
                for suffix in ("", "/graph"):
                    response = self.client.get(
                        f"/internal/v1/executions/{EXECUTION_ID}/evidence{suffix}", headers=self.headers()
                    )
                    self.assertEqual(response.status_code, status, response.text)
                    if status == 200 and suffix:
                        self.assertIn("rule:rule.fixture", response.text)
        self.flush_mock.assert_not_called()

    def test_evidence_projection_matches_formal_schema(self):
        with patch("app.fg_api.httpx.post", side_effect=self.callback):
            response = self.client.get(
                f"/internal/v1/executions/{EXECUTION_ID}/evidence",
                headers=self.headers(),
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        errors = list(
            contract_validator(SPEC, "EvidenceResponse").iter_errors(body)
        )
        self.assertEqual(errors, [], [error.message for error in errors])
        self.assertEqual(body["execution_id"], EXECUTION_ID)
        self.assertEqual(body["actual_dependencies"][0]["version"], "v1")

    def test_evidence_projects_only_matching_validation_result(self):
        from app.d3 import _digest
        from app.fg_support import calculate_so1002_table

        data = {"value": True, "detail": calculate_so1002_table(350), "rows": []}
        data["detail"]["internal_note"] = "must not appear"
        data["detail"].update({"finished_item_id": "FG_A100", "snapshot_date": "2026-04-02",
                               "c2_receipts": [{"call_id": "must remain internal"}]})
        rule = {"id": "rule.fg.so1002_replenishment", "result": True,
                "inputs": {"order_id": "SO1002"}}
        timestamp = "2026-11-29T00:00:00+00:00"
        task_id = "fg_evidence_task"
        store.save_evidence("evd_evidence_contract", EXECUTION_ID, {
            "asset": {"id": "chip-gap-metric", "version": "v1"},
            "task_id": task_id, "rules_applied": [rule], "result_digest": _digest(data),
            "upstream": {"source": "GOVERNED_C2"},
        }, timestamp)
        for match in (True, False):
            with self.subTest(match=match):
                saved = data if match else {**data, "value": False}
                store.save_task(task_id, {"principal_context": {
                    "tenant_id": "42", "user_id": "u1", "application_id": "app1",
                }}, "SUCCESS", EXECUTION_ID, timestamp, result={
                    "execution_id": EXECUTION_ID, "task_id": task_id, "status": "SUCCESS", "data": saved,
                })
                with patch("app.fg_api.httpx.post", side_effect=self.callback):
                    response = self.client.get(
                        f"/internal/v1/executions/{EXECUTION_ID}/evidence", headers=self.headers(),
                    )
                self.assertEqual(response.status_code, 200, response.text)
                projected = response.json()["calculation_basis"]["rules_applied"][0]
                if match:
                    business = response.json()["business_evidence"]
                    self.assertEqual(business["contract"], "de.business-evidence/1.0")
                    self.assertEqual(business["answer"]["rows"], data["detail"]["rows"])
                    self.assertEqual([step["business_step"] for step in business["flow"]],
                                     ["读取业务资料", "应用业务规则", "核对数据来源", "形成业务结论"])
                    self.assertIn("订单 SO1002", business["flow"][0]["result"])
                    self.assertNotIn("7877fb757aed4d6dadbe9abf149e5329", str(business))
                    self.assertEqual(projected["detail"]["rows"], data["detail"]["rows"])
                    self.assertEqual(set(projected["detail"]), {"columns", "rows", "calculation_inputs",
                                     "finished_item_id", "snapshot_date", "c2_query_count"})
                    self.assertEqual(projected["detail"]["finished_item_id"], "FG_A100")
                    self.assertEqual(projected["detail"]["calculation_inputs"], {
                        "target_quantity": 350, "finished_available": 20, "production_quantity": 330,
                        "material_factors": {"芯片": "1.02", "电路板": "1.01", "外壳": "1", "测试套件": "1"},
                    })
                else:
                    self.assertNotIn("detail", projected)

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
