"""Unexpected downstream exceptions must not leak their text to F/G."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, d2, fg_async_tasks
from app.errors import DeError


class ErrorRedactionTests(unittest.TestCase):
    def test_d2_unexpected_exception_is_redacted(self):
        resolved = {
            "envelope": {
                "capability_type": "BASIC_RULE",
                "payload": {"rule_ref": "rule.secret", "inputs": {}},
            },
            "limit": 100,
            "obligations": [],
        }
        with patch(
            "app.d2.RULE.evaluate",
            side_effect=RuntimeError("secret path /private/token"),
        ):
            with self.assertRaises(DeError) as result:
                d2.dispatch(resolved)
        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.message, "下游执行失败")
        self.assertNotIn("private", json.dumps(result.exception.to_dict()))

    def test_async_unexpected_exception_is_redacted(self):
        task_id = "atask_redaction"
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ):
            fg_async_tasks._save({
                task_id: {
                    "task_id": task_id,
                    "operation": "SERVICE_EXECUTION",
                    "state": "PENDING",
                    "idempotency_key": "redaction-key",
                }
            })
            with patch(
                "app.fg_async_tasks.execute_service_execution",
                side_effect=RuntimeError("secret database password"),
            ):
                fg_async_tasks._run_service_task(
                    task_id,
                    Mock(),
                    "redaction-key",
                    {},
                )
            saved = fg_async_tasks.get_task(task_id)
        self.assertEqual(saved["state"], "FAILED")
        self.assertEqual(saved["error"]["message"], "异步任务执行异常")
        self.assertNotIn("password", json.dumps(saved["error"]))


if __name__ == "__main__":
    unittest.main()
