"""R19: repeatable validation fixtures for F/G ↔ D/E rules mode."""
from __future__ import annotations

import sys
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import capabilities_ext, config, d, e, fg_idempotency, upstream
from app.errors import DeError
from app.fg_service_invoke import execute_service_execution
from app.fg_support import (
    FG_REPLENISHMENT_GAP_V11,
    calculate_so1002_table,
    evaluate_so1002_rule,
    validate_service_arguments,
)


class ValidationFixtureTests(unittest.TestCase):
    def test_service_execution_direct_entry_validates_body_and_idempotency_key(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        cases = (
            (["not", "object"], "key-1"),
            ({"service_ref": {}}, ""),
            ({"service_ref": {}}, "x" * 257),
            (
                {
                    "service_ref": {"service_id": "svc-1", "version": "1"},
                    "arguments": {"invalid": float("nan")},
                },
                "key-1",
            ),
        )
        for body, key in cases:
            with self.subTest(body=body, key_length=len(key)), self.assertRaises(
                DeError
            ) as result:
                execute_service_execution(auth, key, body)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")
        auth.check.assert_not_called()

    def test_d_timeout_code_and_http_status_agree(self):
        error = DeError("EXECUTION_TIMEOUT", "provider timeout")
        self.assertTrue(error.retryable)
        self.assertEqual(d._http_status(error), 504)

    def test_e_partial_preserves_usable_output_and_failure(self):
        definition = {
            "service_id": "svc.test.partial",
            "version": "1.0.0",
            "kind": "SCENARIO",
            "purpose": "R19 partial result fixture",
            "dependencies": {"assets": ["asset.test.partial"]},
            "constraints": {
                "max_steps": 4,
                "fail_policy": "CONTINUE_WITH_PARTIAL",
            },
            "steps": [
                {
                    "id": "ok",
                    "type": "D_CALL",
                    "capability_type": "BASIC_RULE",
                    "target_asset": "asset.test.partial",
                    "output_as": "ok",
                },
                {
                    "id": "bad",
                    "type": "D_CALL",
                    "capability_type": "BASIC_RULE",
                    "target_asset": "asset.test.partial",
                    "output_as": "bad",
                },
            ],
            "output_mapping": {
                "kept": "$ok.value",
                "missing": "$bad.value",
            },
        }

        def dispatch(env):
            if env["task_id"].endswith("_ok"):
                return ({
                    "execution_id": "exe-partial-ok",
                    "status": "SUCCESS",
                    "data": {"value": True},
                    "evidence_ref": "evd-partial-ok",
                }, None)
            return ({
                "execution_id": "exe-partial-bad",
                "status": "FAILED",
                "data": None,
                "error": {
                    "code": "EXECUTION_ERROR",
                    "message": "partial dependency unavailable",
                },
                "evidence_ref": "evd-partial-bad",
            }, None)

        with patch(
            "app.e.store.get_service_record",
            return_value=(definition, "PUBLISHED"),
        ), patch(
            "app.e.store.released_on",
            return_value=True,
        ), patch(
            "app.e.d.handle",
            side_effect=dispatch,
        ):
            result = e.invoke(
                "svc.test.partial",
                "1.0.0",
                {},
                channel="INTERNAL_APPLICATION",
                principal={"tenant_id": "42", "user_id": "u1"},
            )
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["data"], {"kept": True, "missing": None})
        self.assertEqual(result["errors"][0]["message"], "partial dependency unavailable")
        self.assertEqual(
            [step["status"] for step in result["steps"]],
            ["SUCCESS", "FAILED"],
        )
        self.assertEqual(result["evidence_refs"], ["evd-partial-ok", "evd-partial-bad"])

    def _execution_auth(self) -> Mock:
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        auth.headers = {}
        auth.native_principal.return_value = {
            "user_id": "u1",
            "application_id": "app1",
            "client_type": "AGENT",
        }
        return auth

    def test_partial_result_keeps_reason_and_replays_without_reexecution(self):
        partial = {
            "status": "PARTIAL",
            "data": {"summary": "one dependency unavailable"},
            "error": {"code": "EXECUTION_ERROR", "message": "dependency unavailable"},
            "steps": [],
            "execution_ids": [],
            "evidence_refs": [],
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ), patch(
            "app.fg_service_invoke.e.detail",
            return_value=FG_REPLENISHMENT_GAP_V11,
        ), patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "status": "PUBLISHED",
            }],
        ), patch(
            "app.fg_service_invoke.e.invoke",
            return_value=partial,
        ) as invoke:
            first = execute_service_execution(
                self._execution_auth(),
                "partial-key",
                {
                    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                    "arguments": {"order_id": "SO1002", "target_quantity": 350},
                },
            )
            second = execute_service_execution(
                self._execution_auth(),
                "partial-key",
                {
                    "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                    "arguments": {"order_id": "SO1002", "target_quantity": 350},
                },
            )
        self.assertEqual(first["status"], "PARTIAL")
        self.assertEqual(first["error"]["message"], "dependency unavailable")
        self.assertEqual(second, first)
        self.assertEqual(invoke.call_count, 1)

    def test_timeout_leaves_uncertain_claim_and_blocks_same_key(self):
        body = {
            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
            "arguments": {"order_id": "SO1002", "target_quantity": 350},
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ), patch(
            "app.fg_service_invoke.e.detail",
            return_value=FG_REPLENISHMENT_GAP_V11,
        ), patch(
            "app.fg_service_invoke.e.catalog",
            return_value=[{
                "service_id": "replenishment-gap",
                "version": "v1.1",
                "status": "PUBLISHED",
            }],
        ), patch(
            "app.fg_service_invoke.e.invoke",
            side_effect=DeError("RESOURCE_LIMIT_EXCEEDED", "provider timeout"),
        ):
            with self.assertRaises(DeError) as first:
                execute_service_execution(self._execution_auth(), "timeout-key", body)
            with self.assertRaises(DeError) as second:
                execute_service_execution(self._execution_auth(), "timeout-key", body)
        self.assertEqual(first.exception.code, "RESOURCE_LIMIT_EXCEEDED")
        self.assertEqual(second.exception.code, "VERSION_INCOMPATIBLE")
        self.assertTrue(second.exception.detail["recovery_required"])

    def _missing_overtime_rate_db(self, directory: str) -> Path:
        database = Path(directory) / "upstream.db"
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute(
                "CREATE TABLE work_centers("
                "wc_id TEXT PRIMARY KEY, overtime_capacity_per_day REAL, "
                "overtime_cost_rate REAL)"
            )
            connection.execute(
                "INSERT INTO work_centers VALUES (?,?,?)",
                ("WC_SMT_01", 2, None),
            )
        return database

    def _empty_work_center_db(self, directory: str) -> Path:
        database = Path(directory) / "upstream.db"
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.execute(
                "CREATE TABLE work_centers("
                "wc_id TEXT PRIMARY KEY, overtime_capacity_per_day REAL, "
                "overtime_cost_rate REAL)"
            )
        return database

    def test_missing_work_center_metric_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = self._empty_work_center_db(tmp)
            with patch.object(upstream, "UPSTREAM_DB", database):
                result = capabilities_ext.m_overtime_cost(
                    {"workCenter": "WC_NOT_FOUND", "hours": 2}
                )
        self.assertIsNone(result["value"])
        self.assertEqual(result["detail"], "工作中心不存在")

    def test_missing_work_center_rule_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = self._empty_work_center_db(tmp)
            with patch.object(upstream, "UPSTREAM_DB", database):
                result = capabilities_ext.r_overtime_cost_limit(
                    {"workCenter": "WC_NOT_FOUND", "hours": 2, "threshold": 1000}
                )
        self.assertFalse(result["value"])
        self.assertIn("工作中心不存在", result["detail"]["reason_chain"])

    def test_missing_overtime_rate_metric_is_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = self._missing_overtime_rate_db(tmp)
            with patch.object(upstream, "UPSTREAM_DB", database):
                result = capabilities_ext.m_overtime_cost(
                    {"workCenter": "WC_SMT_01", "hours": 2}
                )
        self.assertIsNone(result["value"])
        self.assertIsNone(result["detail"]["rate"])
        self.assertIn("overtime_cost_rate", result["detail"]["missing"])

    def test_missing_overtime_rate_rule_is_not_approved(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = self._missing_overtime_rate_db(tmp)
            with patch.object(upstream, "UPSTREAM_DB", database):
                result = capabilities_ext.r_overtime_cost_limit(
                    {"workCenter": "WC_SMT_01", "hours": 2, "threshold": 1000}
                )
        self.assertIsNone(result["value"])
        self.assertIn("overtime_cost_rate", result["detail"]["missing"])
        self.assertTrue(result["detail"]["reason_chain"])

    def test_service_execution_denied_has_no_business_side_effect(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        auth.check.side_effect = DeError("AUTHORIZATION_DENIED", "denied")
        with patch("app.fg_service_invoke.get_completed", return_value=None), patch(
            "app.fg_service_invoke.digest_conflict", return_value=False
        ), patch("app.fg_service_invoke.e.invoke") as invoke:
            with self.assertRaises(DeError) as result:
                execute_service_execution(
                    auth,
                    "denied-order",
                    {
                        "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                        "arguments": {"order_id": "SO1002", "target_quantity": 350},
                    },
                )
        self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")
        invoke.assert_not_called()

    def test_retired_service_is_rejected_before_invoke(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        retired = {
            "service_id": "replenishment-gap",
            "version": "v1.1",
            "status": "RETIRED",
        }
        with patch("app.fg_service_invoke.get_completed", return_value=None), patch(
            "app.fg_service_invoke.digest_conflict", return_value=False
        ), patch(
            "app.fg_service_invoke.e.detail", return_value=FG_REPLENISHMENT_GAP_V11
        ), patch(
            "app.fg_service_invoke.e.catalog", return_value=[retired]
        ), patch(
            "app.fg_service_invoke.e.invoke"
        ) as invoke:
            with self.assertRaises(DeError) as result:
                execute_service_execution(
                    auth,
                    "retired-order",
                    {
                        "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
                        "arguments": {"order_id": "SO1002", "target_quantity": 350},
                    },
                )
        self.assertEqual(result.exception.code, "CAPABILITY_UNAVAILABLE")
        invoke.assert_not_called()

    def test_missing_target_quantity_is_not_defaulted(self):
        with self.assertRaises(DeError) as result:
            evaluate_so1002_rule({"order_id": "SO1002"})
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_non_integer_quantity_is_rejected_without_coercion(self):
        for value in ("350", True, 350.0):
            with self.subTest(value=value), self.assertRaises(DeError) as result:
                evaluate_so1002_rule(
                    {"order_id": "SO1002", "target_quantity": value}
                )
            self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_missing_order_is_rejected(self):
        with self.assertRaises(DeError) as result:
            evaluate_so1002_rule({"target_quantity": 350})
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_target_quantity_boundaries(self):
        self.assertEqual(
            calculate_so1002_table(1)["type"],
            "TABLE",
        )
        self.assertEqual(
            calculate_so1002_table(100000)["type"],
            "TABLE",
        )
        for invalid in (0, 100001):
            with self.subTest(invalid=invalid), self.assertRaises(DeError) as result:
                calculate_so1002_table(invalid)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_low_quantity_has_zero_chip_gap(self):
        table = calculate_so1002_table(5)
        self.assertIn("原始缺口0", table["summary"])
        chip_row = table["rows"][0]
        self.assertEqual(chip_row[0], "芯片")
        self.assertEqual(chip_row[3], "0")

    def test_unknown_order_rejected(self):
        with self.assertRaises(DeError) as result:
            evaluate_so1002_rule({"order_id": "SO1999", "target_quantity": 350})
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_service_input_schema_rejects_unknown_order(self):
        with self.assertRaises(DeError) as result:
            validate_service_arguments(
                FG_REPLENISHMENT_GAP_V11,
                {"order_id": "SO1999", "target_quantity": 350},
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_service_input_schema_rejects_missing_fields(self):
        for arguments in (
            {"order_id": "SO1002"},
            {"target_quantity": 350},
            {},
        ):
            with self.subTest(arguments=arguments), self.assertRaises(DeError) as result:
                validate_service_arguments(FG_REPLENISHMENT_GAP_V11, arguments)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_so1002_multi_material_rows_at_target_350(self):
        """R19-β: 多物料合成表（芯片/电路板/外壳/测试套件）与 Go SO1002 链对齐。"""
        table = calculate_so1002_table(350)
        self.assertEqual(len(table["rows"]), 4)
        names = [row[0] for row in table["rows"]]
        self.assertEqual(names, ["芯片", "电路板", "外壳", "测试套件"])
        self.assertIn("336.6", table["summary"])
        chip_gap = float(table["rows"][0][3])
        self.assertGreater(chip_gap, float(table["rows"][1][3]))


if __name__ == "__main__":
    unittest.main()
