"""BASIC_METRIC context receipts are bound to delegate, target and level."""
from __future__ import annotations

import sys
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_context_receipt, fg_support
from app.errors import DeError


PRINCIPAL = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
}
TARGET = {"asset_id": "metric-1"}


class ContextReceiptPreconditionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()

    def tearDown(self):
        self.data.stop()
        self.temporary.cleanup()

    def test_bound_execution_context_receipt_passes(self):
        receipt = fg_support.issue_context_receipt(
            PRINCIPAL,
            {"metric-1": "v1"},
            "EXECUTION_CONTEXT",
        )
        self.assertRegex(receipt, r"^ctx_[0-9a-f]{32}$")
        fg_support.validate_execution_context_receipt(
            PRINCIPAL,
            TARGET,
            {"context_receipt": receipt},
        )

    def test_missing_expired_target_level_and_principal_mismatch_fail(self):
        receipt = fg_support.issue_context_receipt(
            PRINCIPAL,
            {"metric-1": "v1"},
            "EXECUTION_CONTEXT",
        )
        cases = (
            (PRINCIPAL, TARGET, None, "INVALID_REQUEST"),
            (PRINCIPAL, TARGET, {"context_receipt": "ctx_unknown"}, "INVALID_REQUEST"),
            (
                PRINCIPAL,
                {"asset_id": "other-metric"},
                {"context_receipt": receipt},
                "INVALID_REQUEST",
            ),
            (
                {**PRINCIPAL, "actor_user_id": "other"},
                TARGET,
                {"context_receipt": receipt},
                "AUTHORIZATION_DENIED",
            ),
        )
        for principal, target, preconditions, code in cases:
            with self.subTest(code=code, preconditions=preconditions), self.assertRaises(
                DeError
            ) as result:
                fg_support.validate_execution_context_receipt(
                    principal,
                    target,
                    preconditions,
                )
            self.assertEqual(result.exception.code, code)

        data = fg_context_receipt._load()
        data[receipt]["level"] = "STANDARD"
        fg_context_receipt._save(data)
        with self.assertRaises(DeError) as result:
            fg_support.validate_execution_context_receipt(
                PRINCIPAL,
                TARGET,
                {"context_receipt": receipt},
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

        data = fg_context_receipt._load()
        data[receipt]["level"] = "EXECUTION_CONTEXT"
        data[receipt]["expires"] = (
            datetime.now(timezone.utc) - timedelta(seconds=1)
        ).isoformat()
        fg_context_receipt._save(data)
        with self.assertRaises(DeError) as result:
            fg_support.validate_execution_context_receipt(
                PRINCIPAL,
                TARGET,
                {"context_receipt": receipt},
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")
        self.assertNotIn(receipt, fg_context_receipt._load())

    def test_receipt_survives_process_restart(self):
        receipt = fg_support.issue_context_receipt(
            PRINCIPAL,
            {"metric-1": "v1"},
            "EXECUTION_CONTEXT",
        )
        code = (
            "from app import fg_support;"
            "fg_support.validate_execution_context_receipt("
            f"{PRINCIPAL!r},{TARGET!r},{{'context_receipt':{receipt!r}}})"
        )
        env = {
            **os.environ,
            "DE_DATA_DIR": self.temporary.name,
            "PYTHONUTF8": "1",
        }
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_corrupt_receipt_store_fails_closed(self):
        fg_context_receipt._path().write_text("{not-json", encoding="utf-8")
        with self.assertRaises(DeError) as result:
            fg_support.validate_execution_context_receipt(
                PRINCIPAL,
                TARGET,
                {"context_receipt": "ctx_corrupt"},
            )
        self.assertEqual(result.exception.code, "INTERNAL_ERROR")
        self.assertEqual(
            fg_context_receipt._path().read_text(encoding="utf-8"),
            "{not-json",
        )


if __name__ == "__main__":
    unittest.main()
