"""Cancel Idempotency-Key replays the same body."""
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


class CancelIdempotentTests(unittest.TestCase):
    def test_cancel_replay_by_idempotency_key(self):
        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Invocation-Purpose": "execution_cancel",
            "Idempotency-Key": "cancel-idem-key-1",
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
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    client = TestClient(app)
                    first = client.post("/internal/v1/executions/exe_unknown/cancel", json={}, headers=headers).json()
                    second = client.post("/internal/v1/executions/exe_unknown/cancel", json={}, headers=headers).json()
        self.assertEqual(first["status"], second["status"])
        self.assertEqual(first["cancel_request_id"], second["cancel_request_id"])


if __name__ == "__main__":
    unittest.main()