"""FGX-14 seed: execution-requests/lookup on fg_api."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config
from app.fg_idempotency import lookup, owner_key, request_digest, save_completed


class ExecutionLookupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        config.DATA_DIR = Path(self.tmp.name)

    def test_lookup_returns_completed_service_payload(self):
        principal = {"tenant_id": "42", "application_id": "app1", "actor_user_id": "u1"}
        body = {
            "service_ref": {"service_id": "replenishment-gap", "version": "v1.1"},
            "arguments": {"order_id": "SO1002", "target_quantity": 10},
        }
        digest = request_digest(body)
        payload = {"status": "SUCCESS", "result": {"summary": "ok"}}
        save_completed(
            owner_key(principal),
            "SERVICE_EXECUTION",
            "idem-1",
            digest,
            payload,
            execution_id="exe-1",
            service_execution_id="svc-1",
        )
        row = lookup(owner_key(principal), "SERVICE_EXECUTION", "idem-1", digest)
        self.assertEqual(row["state"], "COMPLETED")
        self.assertEqual(row["service_result"]["status"], "SUCCESS")

    def test_lookup_unknown_when_missing(self):
        row = lookup("42:app:u", "SERVICE_EXECUTION", "missing", "sha256:" + "0" * 64)
        self.assertEqual(row["state"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()