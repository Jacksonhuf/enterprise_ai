"""D3 evidence masks plan data as well as steps and rule inputs."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import d3


class EvidenceRedactionTests(unittest.TestCase):
    def test_credential_named_fields_are_masked_by_default(self):
        values = {
            "password": "secret-password",
            "token": "token-value",
            "authorization": "Bearer private",
            "secret": "hidden",
            "credential": "credential-ref",
        }
        masked = d3._mask(values)
        for key, source in values.items():
            with self.subTest(key=key):
                self.assertEqual(masked[key], "*" * len(source))

    def test_camel_and_database_secret_fields_are_fully_masked(self):
        values = {
            "clientSecret": "client-secret",
            "apiKey": "api-key",
            "private_key": "private-key",
            "database_url": "postgres://user:pass@host/db",
            "Cookie": "session=private",
            "sessionToken": "session-token",
        }
        masked = d3._mask(values)
        for key, source in values.items():
            with self.subTest(key=key):
                self.assertEqual(masked[key], "*" * len(source))

    def test_plan_sensitive_fields_are_masked(self):
        resolved = {
            "envelope": {
                "capability_type": "BASIC_RULE",
                "principal_context": {"user_id": "user-123456"},
            },
            "asset": {"id": "asset-1", "version": "v1"},
            "asset_kind": "B1",
            "obligations": [],
        }
        outcome = {
            "status": "SUCCESS",
            "data": {"value": True},
            "plan": [
                {
                    "customer": "上海联华",
                    "nested": {"phone": "13800138000", "safe": "visible"},
                }
            ],
            "steps": [],
            "rules_applied": [],
        }
        with patch.object(d3, "_upstream_block", return_value={}), patch.object(
            d3.store, "save_evidence"
        ) as save:
            d3.record(resolved, outcome, "task-1")
        payload = save.call_args.args[2]
        for key, source in (
            (payload["plan"][0]["customer"], "上海联华"),
            (payload["plan"][0]["nested"]["phone"], "13800138000"),
        ):
            self.assertEqual(len(key), len(source))
            self.assertEqual(key[0], source[0])
            self.assertEqual(key[-1], source[-1])
            self.assertEqual(set(key[1:-1]), {"*"})
        self.assertEqual(payload["plan"][0]["nested"]["safe"], "visible")
        self.assertTrue(payload["principal"]["user_id"].endswith("***"))


if __name__ == "__main__":
    unittest.main()
