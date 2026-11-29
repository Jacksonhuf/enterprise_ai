"""Execution and diagnostic read limits reject non-positive values."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_async_tasks, scenario
from app.api import app
from app.adapters import DocAdapter
from app.d1 import _c_limit
from app.errors import DeError


class LimitBoundsTests(unittest.TestCase):
    def test_async_idempotency_key_length_is_bounded(self):
        auth = Mock()
        auth.principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.dict(os.environ, {"DE_FG_ASYNC_TASKS": "1"}, clear=False):
            with self.assertRaises(DeError) as result:
                fg_async_tasks.submit_service_task(
                    auth,
                    "x" * 257,
                    {
                        "operation": "SERVICE_EXECUTION",
                        "service_ref": {
                            "service_id": "replenishment-gap",
                            "version": "v1.1",
                        },
                        "arguments": {
                            "order_id": "SO1002",
                            "target_quantity": 350,
                        },
                    },
                )
            self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_execution_options_reject_non_positive_values(self):
        for options in (
            {"limit": -1, "timeout_ms": 5000},
            {"limit": 0, "timeout_ms": 5000},
            {"limit": 100, "timeout_ms": -1},
            {"limit": 100, "timeout_ms": 0},
        ):
            with self.subTest(options=options), self.assertRaises(DeError) as result:
                _c_limit({"execution_options": options}, {})
            self.assertEqual(result.exception.code, "RESOURCE_LIMIT_EXCEEDED")

    def test_execution_options_reject_non_integer_values(self):
        for options in (
            {"limit": "5", "timeout_ms": 5000},
            {"limit": True, "timeout_ms": 5000},
            {"limit": 100, "timeout_ms": "5000"},
        ):
            with self.subTest(options=options), self.assertRaises(DeError) as result:
                _c_limit({"execution_options": options}, {})
            self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_execution_timeout_below_contract_minimum_is_rejected(self):
        for timeout in (1, 99):
            with self.subTest(timeout=timeout), self.assertRaises(DeError) as result:
                _c_limit(
                    {
                        "execution_options": {
                            "limit": 100,
                            "timeout_ms": timeout,
                        }
                    },
                    {},
                )
            self.assertEqual(
                result.exception.code,
                "RESOURCE_LIMIT_EXCEEDED",
            )

    def test_upstream_table_limit_is_bounded(self):
        client = TestClient(app)
        for limit in (-1, 0, 201):
            with self.subTest(limit=limit):
                response = client.get(
                    "/upstream/v1/tables/work_centers",
                    params={"limit": limit},
                )
                self.assertEqual(response.status_code, 422)

    def test_direct_document_top_k_rejects_negative(self):
        with self.assertRaises(DeError) as result:
            DocAdapter().execute({"query": "supply", "top_k": -1}, {})
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_scenario_sample_rejects_negative_limit(self):
        with patch("app.scenario.table_of", return_value="work_centers"):
            with self.assertRaises(DeError) as result:
                scenario.sample("WorkCenter", limit=-1)
        self.assertEqual(result.exception.code, "INVALID_REQUEST")


if __name__ == "__main__":
    unittest.main()
