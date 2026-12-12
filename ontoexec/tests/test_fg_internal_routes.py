"""Unit tests for F/G internal routes (catalog, validate, evidence projection)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import store
from app.config import DATA_DIR
from app.fg_support import (
    calculate_so1002_table,
    evidence_response,
    paginate,
    validate_references,
    issue_context_receipt,
)
from app.errors import DeError


class _AuthStub:
    def __init__(self, deny: set[tuple[str, str, str]] | None = None):
        self.deny = deny or set()

    def check(self, kind, resource_id, action):
        if (kind, resource_id, action) in self.deny:
            raise DeError("AUTHORIZATION_DENIED", "denied")
        return {"decision": "ALLOW", "policy_revision": "demo-policy-v1"}


class FgInternalTests(unittest.TestCase):
    def test_paginate_cursor(self):
        rows = list(range(25))
        page = paginate(rows, {"limit": 10, "cursor": "10"})
        self.assertEqual(len(page["items"]), 10)
        self.assertEqual(page["items"][0], 10)
        self.assertEqual(page["next_cursor"], "20")

    def test_validate_references_pass(self):
        auth = _AuthStub()
        body = validate_references(
            auth,
            [
                {"kind": "ASSET", "id": "inventory-policy", "version": "v1"},
                {"kind": "ASSET", "id": "chip-gap-metric", "version": "v1"},
            ],
            "draft-1",
            "APPLICATION_RELEASE",
        )
        self.assertEqual(body["status"], "PASS")
        self.assertEqual(len(body["items"]), 2)

    def test_validate_references_blocked(self):
        auth = _AuthStub({("SERVICE", "unknown-svc", "reference.validate")})
        body = validate_references(
            auth,
            [{"kind": "SERVICE", "id": "unknown-svc", "version": "9.9"}],
            "draft-1",
            "APPLICATION_RELEASE",
        )
        self.assertEqual(body["status"], "BLOCKED")

    def test_evidence_response_maps_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["DE_DATA_DIR"] = tmp
            import app.config as cfg

            cfg.DATA_DIR = Path(tmp)
            cfg.PLATFORM_DB = Path(tmp) / "platform.db"
            store.init()
            execution_id = "exe_test123"
            store.save_execution(
                {
                    "execution_id": execution_id,
                    "task_id": "fg_task",
                    "capability_type": "BASIC_RULE",
                    "capability_version": "1.0.0",
                    "status": "SUCCESS",
                    "duration_ms": 1,
                    "created_at": "2026-11-23T00:00:00+00:00",
                }
            )
            payload = {
                "asset": {"id": "chip-gap-metric", "version": "v1"},
                "steps": [{"step": 1}],
                "upstream": {"source": "EXPLICIT_REQUEST_INPUT"},
            }
            store.save_evidence("evd1", execution_id, payload, "2026-11-23T00:00:00+00:00")
            store.save_task(
                "fg_task",
                {
                    "principal_context": {
                        "user_id": "u_demo",
                        "tenant_id": "3",
                        "application_id": "app1",
                    },
                },
                "SUCCESS",
                execution_id,
                "2026-11-23T00:00:00+00:00",
                None,
                None,
            )
            out = evidence_response(
                execution_id,
                {"actor_user_id": "u_demo", "tenant_id": "3", "application_id": "app1"},
            )
            self.assertEqual(out["execution_id"], execution_id)
            self.assertEqual(out["status"], "SUCCESS")
            self.assertTrue(out["actual_dependencies"])


class FgSo1002RuleTests(unittest.TestCase):
    def test_chip_gap_for_350(self):
        table = calculate_so1002_table(350)
        self.assertIn("276.6", table["summary"])
        self.assertIn("336.6", table["summary"])


if __name__ == "__main__":
    unittest.main()
