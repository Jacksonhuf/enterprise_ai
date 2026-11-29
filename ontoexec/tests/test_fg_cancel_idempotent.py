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

from app import config, fg_cancel
from app.fg_api import app


class CancelIdempotentTests(unittest.TestCase):
    def test_cancel_store_path_follows_runtime_data_directory(self):
        with tempfile.TemporaryDirectory() as first_dir, \
                tempfile.TemporaryDirectory() as second_dir:
            first = Path(first_dir)
            second = Path(second_dir)
            with patch.object(config, "DATA_DIR", first):
                fg_cancel.record(
                    "scope-first",
                    {"target_id": "exe-first", "status": "ACCEPTED"},
                )
            self.assertTrue((first / "fg_cancel_requests.json").is_file())
            self.assertFalse((second / "fg_cancel_requests.json").exists())

            with patch.object(config, "DATA_DIR", second):
                self.assertIsNone(fg_cancel.replay("scope-first"))
                fg_cancel.record(
                    "scope-second",
                    {"target_id": "exe-second", "status": "CANCELED"},
                )
                self.assertEqual(
                    fg_cancel.replay("scope-second")["target_id"],
                    "exe-second",
                )
            self.assertTrue((second / "fg_cancel_requests.json").is_file())

    def test_cancel_replay_by_idempotency_key(self):
        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "cancel-idempotent-1",
            "X-Invocation-Purpose": "execution_cancel",
            "Idempotency-Key": "cancel-idem-key-1",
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
                from app.fg_idempotency import save_completed

                save_completed("42:app1:u1", "DIRECT_EXECUTION", "exec-key", "sha256:" + "a" * 64,
                               {"status": "SUCCESS"}, execution_id="exe_owned",
                               principal={"tenant_id": "42", "application_id": "app1", "actor_user_id": "u1"},
                               resource={"type": "ASSET", "id": "rule-1", "actions": ["execution.invoke"]})
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    client = TestClient(app)
                    first = client.post("/internal/v1/executions/exe_owned/cancel", json={"reason": "user_stop"}, headers=headers).json()
                    second = client.post("/internal/v1/executions/exe_owned/cancel", json={"reason": "user_stop"}, headers=headers).json()
        self.assertEqual(first["status"], second["status"])
        self.assertEqual(first["cancel_request_id"], second["cancel_request_id"])


if __name__ == "__main__":
    unittest.main()
