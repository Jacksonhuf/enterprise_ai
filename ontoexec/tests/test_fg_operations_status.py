"""FGX-11 exposes authenticated, contract-valid module operations status."""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker, RefResolver
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_api


ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads((ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
RESPONSE_SCHEMA = SPEC["components"]["schemas"]["OperationsResponse"]
HEADERS = {
    "Authorization": "Bearer operations-status-token",
    "X-Request-ID": "operations-request-1",
}


class OperationsStatusTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "operations-status-token",
                "DE_FG_DOWNSTREAM": "rules",
            },
            clear=False,
        )
        self.env.start()
        self.outbox = patch(
            "app.fg_api.outbox_delivery_snapshot",
            return_value={"outbox_delivery_status": "CLEAR"},
        )
        self.outbox.start()
        self.cancel_store = patch(
            "app.fg_cancel.cancel_store_status",
            return_value="AVAILABLE",
        )
        self.cancel_store.start()
        self.cancel_intent = patch(
            "app.fg_cancel_intent.intent_store_status",
            return_value="AVAILABLE",
        )
        self.cancel_intent.start()
        self.completion_pending = patch(
            "app.fg_idempotency.completion_recovery_pending_count",
            return_value=0,
        )
        self.completion_pending.start()
        self.sync_journal = patch(
            "app.fg_in_flight.journal_store_status",
            return_value="AVAILABLE",
        )
        self.sync_journal.start()
        self.async_enabled = patch(
            "app.fg_async_tasks.async_tasks_enabled",
            return_value=False,
        )
        self.async_enabled.start()
        self.async_status = patch(
            "app.fg_async_tasks.async_task_store_status",
            return_value="DISABLED",
        )
        self.async_status.start()
        self.async_abort = patch(
            "app.fg_abort_signal.async_abort_enabled",
            return_value=False,
        )
        self.async_abort.start()
        self.abort_status = patch(
            "app.fg_abort_signal.abort_store_status",
            return_value="AVAILABLE",
        )
        self.abort_status.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.abort_status.stop()
        self.async_abort.stop()
        self.async_status.stop()
        self.async_enabled.stop()
        self.sync_journal.stop()
        self.completion_pending.stop()
        self.cancel_intent.stop()
        self.cancel_store.stop()
        self.outbox.stop()
        self.env.stop()

    def assert_contract(self, body):
        validator = Draft202012Validator(
            RESPONSE_SCHEMA,
            resolver=RefResolver.from_schema(SPEC),
            format_checker=FormatChecker(),
        )
        errors = list(validator.iter_errors(body))
        self.assertEqual(errors, [], [error.message for error in errors])

    def test_service_identity_is_sufficient_and_response_matches_contract(self):
        with patch(
            "app.fg_api.httpx.post",
            side_effect=AssertionError("identity callback must not be called"),
        ), patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        self.assertEqual(
            [module["module"] for module in body["modules"]],
            ["A", "B", "C", "D", "E"],
        )
        self.assertEqual(
            {module["module"]: module["status"] for module in body["modules"]},
            {
                "A": "UNKNOWN",
                "B": "UNKNOWN",
                "C": "UNKNOWN",
                "D": "UP",
                "E": "UP",
            },
        )
        capabilities = {
            capability["name"]: capability
            for capability in body["integration_capabilities"]
        }
        self.assertTrue(capabilities["RESOURCE_PROJECTION"]["enabled"])
        self.assertIn("inventory-policy", capabilities["RESOURCE_PROJECTION"]["reason"])

    def test_missing_request_id_and_invalid_service_identity_are_rejected(self):
        with patch("app.fg_api.httpx.post") as callback:
            missing = self.client.get(
                "/internal/v1/operations/status",
                headers={"Authorization": "Bearer operations-status-token"},
            )
            denied = self.client.get(
                "/internal/v1/operations/status",
                headers={
                    **HEADERS,
                    "Authorization": "Bearer wrong-token",
                },
            )

        callback.assert_not_called()
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()["error"]["code"], "INVALID_REQUEST")
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(
            denied.json()["error"]["code"],
            "AUTHENTICATION_REQUIRED",
        )
        self.assertEqual(
            denied.json()["request_id"],
            HEADERS["X-Request-ID"],
        )
        self.assertEqual(
            set(denied.json()["error"]),
            {"code", "message", "retryable"},
        )
        self.assertEqual(
            set(missing.json()["error"]),
            {"code", "message", "retryable"},
        )

    def test_store_failure_is_reported_without_claiming_capability(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "DOWN")
        self.assertEqual(modules["E"]["status"], "DOWN")
        capabilities = {
            capability["name"]: capability
            for capability in body["integration_capabilities"]
        }
        self.assertFalse(capabilities["REFERENCE_VALIDATION"]["enabled"])
        self.assertFalse(capabilities["EXECUTION_CANCEL"]["enabled"])
        self.assertFalse(
            capabilities["SERVICE_EXECUTION_CANCEL"]["enabled"]
        )
        self.assertFalse(
            capabilities["ATOMIC_IDEMPOTENCY_LOOKUP"]["enabled"]
        )

    def test_unexpected_status_exception_uses_safe_internal_error(self):
        with patch(
            "app.fg_api.build_operations_status",
            side_effect=RuntimeError("private status failure"),
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers={
                    **HEADERS,
                    "X-Request-ID": "operations-unexpected-1",
                },
            )

        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(
            response.json(),
            {
                "request_id": "operations-unexpected-1",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "执行服务发生未预期异常",
                    "retryable": True,
                },
            },
        )

    def test_integrated_mode_marks_missing_business_store_degraded(self):
        with patch.dict(
            os.environ,
            {"DE_FG_DOWNSTREAM": "integrated"},
            clear=False,
        ), patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_api.scenario.database_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "DEGRADED")
        self.assertEqual(modules["E"]["status"], "UP")

    def test_context_receipt_store_failure_degrades_d_without_down_claim(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_context_receipt.receipt_store_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "DEGRADED")
        self.assertIn("context receipt", modules["D"]["summary"])
        self.assertEqual(modules["E"]["status"], "UP")

    def test_completion_cache_failure_degrades_d_without_down_claim(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_idempotency.completion_store_status",
            return_value="UNAVAILABLE",
        ), patch(
            "app.fg_idempotency.completion_recovery_pending_count",
            return_value=None,
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "DEGRADED")
        self.assertIn("execution cache", modules["D"]["summary"])
        self.assertEqual(modules["E"]["status"], "DEGRADED")

    def test_outbox_failure_or_exhaustion_degrades_e(self):
        cases = (
            (
                "unavailable",
                patch(
                    "app.fg_api.outbox_delivery_snapshot",
                    side_effect=ValueError("private outbox detail"),
                ),
            ),
            (
                "exhausted",
                patch(
                    "app.fg_api.outbox_delivery_snapshot",
                    return_value={
                        "outbox_delivery_status": "EXHAUSTED",
                        "outbox_exhausted": 1,
                    },
                ),
            ),
        )
        for name, outbox_patch in cases:
            with self.subTest(case=name), outbox_patch, patch(
                "app.fg_api.store.database_status",
                return_value="AVAILABLE",
            ):
                response = self.client.get(
                    "/internal/v1/operations/status",
                    headers=HEADERS,
                )
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assert_contract(body)
            modules = {
                module["module"]: module
                for module in body["modules"]
            }
            self.assertEqual(modules["D"]["status"], "UP")
            self.assertEqual(modules["E"]["status"], "DEGRADED")
            self.assertIn("event outbox", modules["E"]["summary"])
            self.assertNotIn("private outbox detail", response.text)

    def test_cancel_store_failure_disables_cancel_capabilities(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_cancel.cancel_store_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["E"]["status"], "DEGRADED")
        capabilities = {
            capability["name"]: capability
            for capability in body["integration_capabilities"]
        }
        self.assertFalse(capabilities["EXECUTION_CANCEL"]["enabled"])
        self.assertFalse(
            capabilities["SERVICE_EXECUTION_CANCEL"]["enabled"]
        )

    def test_pending_completion_recovery_degrades_e(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_idempotency.completion_recovery_pending_count",
            return_value=1,
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["E"]["status"], "DEGRADED")
        self.assertIn("completion event recovery", modules["E"]["summary"])

    def test_sync_journal_failure_degrades_d(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_in_flight.journal_store_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "DEGRADED")
        self.assertIn("journal", modules["D"]["summary"])
        self.assertEqual(modules["E"]["status"], "UP")

    def test_enabled_async_task_store_failure_degrades_e(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_async_tasks.async_tasks_enabled",
            return_value=True,
        ), patch(
            "app.fg_async_tasks.async_task_store_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "UP")
        self.assertEqual(modules["E"]["status"], "DEGRADED")
        self.assertIn("asynchronous task", modules["E"]["summary"])

    def test_enabled_cooperative_abort_store_failure_degrades_e(self):
        with patch(
            "app.fg_api.store.database_status",
            return_value="AVAILABLE",
        ), patch(
            "app.fg_abort_signal.async_abort_enabled",
            return_value=True,
        ), patch(
            "app.fg_abort_signal.abort_store_status",
            return_value="UNAVAILABLE",
        ):
            response = self.client.get(
                "/internal/v1/operations/status",
                headers=HEADERS,
            )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assert_contract(body)
        modules = {module["module"]: module for module in body["modules"]}
        self.assertEqual(modules["D"]["status"], "UP")
        self.assertEqual(modules["E"]["status"], "DEGRADED")
        self.assertIn("cooperative abort", modules["E"]["summary"])


if __name__ == "__main__":
    unittest.main()
