"""R12-γ: D/E denies requests when F/G callback is unreachable."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fg_api import app


class CallbackUnreachableTests(unittest.TestCase):
    def test_signed_call_denied_when_fg_url_dead(self):
        dead = "http://127.0.0.1:9"
        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Invocation-Purpose": "application_configuration",
        }
        with tempfile.TemporaryDirectory() as tmp:
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": dead,
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_DATA_DIR": tmp,
                },
                clear=False,
            ):
                client = TestClient(app)
                r = client.post("/internal/v1/services/discover", json={"channel": "INTERNAL_APPLICATION", "query": ""}, headers=headers)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"]["code"], "AUTHORIZATION_DENIED")


if __name__ == "__main__":
    unittest.main()
