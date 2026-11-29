"""Native D/E HTTP writes reject Python-only non-finite JSON constants."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api import app


class NativeJSONIntegrityTests(unittest.TestCase):
    def test_direct_task_rejects_nan_before_dispatch(self):
        raw = (
            '{"task_id":"tsk_native_nan",'
            '"capability_type":"BASIC_RULE",'
            '"target":{"asset_id":"asset-1"},'
            '"payload":{"rule_ref":"rule.fixture","inputs":{"quantity":NaN}},'
            '"correlation_context":{"request_id":"request-1"},'
            '"principal_context":{"user_id":"u1"}}'
        )
        with patch("app.api.handle") as handle:
            response = TestClient(app).post(
                "/d/v1/tasks",
                content=raw,
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(
            response.json()["detail"]["error"]["code"],
            "INVALID_REQUEST",
        )
        self.assertEqual(
            response.json()["detail"]["error"]["detail"]["path"],
            "payload/inputs/quantity",
        )
        handle.assert_not_called()

    def test_service_definition_rejects_nan_before_store(self):
        raw = (
            '{"service_id":"svc.invalid.nan","version":"1.0.0",'
            '"steps":[{"threshold":Infinity}]}'
        )
        with patch.dict(os.environ, {"DE_ADMIN": "1"}, clear=False), patch(
            "app.api.e.define"
        ) as define:
            response = TestClient(app).post(
                "/e/v1/services",
                content=raw,
                headers={"Content-Type": "application/json"},
            )
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(
            response.json()["detail"]["error"]["code"],
            "INVALID_REQUEST",
        )
        define.assert_not_called()


if __name__ == "__main__":
    unittest.main()
