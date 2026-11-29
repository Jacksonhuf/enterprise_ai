"""Unbound caller hints cannot expose cancellation intents on unknown lookups."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch

from app.fg_api import app
from app.fg_cancel_intent import record_intent


class CancelIntentUnknownLookupTests(unittest.TestCase):
    def test_unknown_lookup_with_cancel_intent(self):
        headers_lookup = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "cancel-intent-unknown-1",
            "X-Invocation-Purpose": "execution_recovery",
        }
        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                }

        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": "http://127.0.0.1:9",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_DATA_DIR": tmp,
                },
                clear=False,
            ):
                import importlib
                from app import config as de_config

                importlib.reload(de_config)
                record_intent("exe_orphan_1")
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    client = TestClient(app)
                    lookup = client.post(
                        "/internal/v1/execution-requests/lookup",
                        json={
                            "operation": "SERVICE_EXECUTION",
                            "idempotency_key": "missing-key",
                            "request_digest": "sha256:" + "a" * 64,
                            "execution_id": "exe_orphan_1",
                        },
                        headers=headers_lookup,
                    ).json()
        self.assertEqual(lookup.get("state"), "UNKNOWN")
        self.assertNotIn("cancel_intent_recorded", lookup)
        self.assertNotIn("execution_id", lookup)


if __name__ == "__main__":
    unittest.main()
