"""R14: unknown cancellation targets fail closed."""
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


class ExecutionCancelTests(unittest.TestCase):
    def test_unknown_cancel_is_unavailable(self):
        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "execution-cancel-unknown-1",
            "X-Invocation-Purpose": "execution_cancel",
        }
        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "decision": "ALLOW",
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                }

        with tempfile.TemporaryDirectory() as tmp, \
                patch("app.fg_idempotency.DATA_DIR", Path(tmp)), \
                patch("app.fg_cancel.DATA_DIR", Path(tmp)), \
                patch("app.config.DATA_DIR", Path(tmp)):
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
                    r = client.post("/internal/v1/executions/exe_test/cancel", json={"reason": "user_stop"}, headers=headers)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], "ASSET_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
