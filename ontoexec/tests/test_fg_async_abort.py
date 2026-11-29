"""DE_FG_ASYNC_ABORT cooperatively stops optional_validate_delay."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch

from app.errors import DeError
from app.fg_api import app


class AsyncAbortTests(unittest.TestCase):
    def test_delay_aborts_when_signal_set(self):
        from app import config as de_config
        from app.fg_abort_signal import request_abort
        from app.fg_support import optional_validate_delay

        with tempfile.TemporaryDirectory() as tmp, \
                patch("app.fg_idempotency.DATA_DIR", Path(tmp)), \
                patch("app.fg_cancel.DATA_DIR", Path(tmp)), \
                patch("app.config.DATA_DIR", Path(tmp)):
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "DE_FG_VALIDATE_DELAY_MS": "400",
                    "DE_FG_ASYNC_ABORT": "1",
                    "DE_DATA_DIR": tmp,
                },
                clear=False,
            ):
                importlib.reload(de_config)
                request_abort("svc_abort_unit")
                with self.assertRaises(DeError) as ctx:
                    optional_validate_delay("svc_abort_unit")
                self.assertEqual(ctx.exception.code, "EXECUTION_ERROR")
                self.assertEqual(ctx.exception.detail.get("abort_reason"), "cancel_signal")

    def test_cancel_accepted_when_in_flight_and_async_enabled(self):
        from app.fg_in_flight import service_execution_in_flight

        headers_cancel = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-abort-cancel-1",
            "X-Invocation-Purpose": "execution_cancel",
            "Idempotency-Key": "cancel-async-1",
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
                    "DE_FG_ASYNC_ABORT": "1",
                },
                clear=False,
            ):
                from app import config as de_config

                importlib.reload(de_config)
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    with service_execution_in_flight("svc_async_abort", principal={"tenant_id": "42", "application_id": "app1", "actor_user_id": "u1"}, resource={"type": "SERVICE", "id": "svc-1", "actions": ["service.invoke"]}):
                        client = TestClient(app)
                        cancel = client.post(
                            "/internal/v1/service-executions/svc_async_abort/cancel",
                            json={"reason": "test_abort"},
                            headers=headers_cancel,
                        )
        self.assertEqual(cancel.status_code, 200)
        body = cancel.json()
        self.assertEqual(body.get("status"), "ACCEPTED")
        self.assertNotIn("downstream_abort_signaled", body)


if __name__ == "__main__":
    unittest.main()
