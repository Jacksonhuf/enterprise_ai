"""Lookup surfaces cancel_intent_recorded after CANCEL_RECEIVED."""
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
from app.fg_in_flight import service_execution_in_flight
from app.fg_idempotency import save_completed


class CancelIntentLookupTests(unittest.TestCase):
    def test_lookup_shows_cancel_intent(self):
        headers_cancel = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "cancel-intent-request-1",
            "X-Invocation-Purpose": "execution_cancel",
        }
        headers_lookup = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "cancel-intent-lookup-1",
            "X-Invocation-Purpose": "execution_recovery",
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
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    with service_execution_in_flight("svc_intent_1", "exe_intent_1", principal={"tenant_id": "42", "application_id": "app1", "actor_user_id": "u1"}, resource={"type": "SERVICE", "id": "svc-1", "actions": ["service.invoke"]}):
                        client = TestClient(app)
                        client.post(
                            "/internal/v1/service-executions/svc_intent_1/cancel",
                            json={"reason": "user_stop"},
                            headers=headers_cancel,
                        )
                save_completed(
                    "42:app1:u1",
                    "SERVICE_EXECUTION",
                    "idem-intent-1",
                    "sha256:" + "a" * 64,
                    {"status": "SUCCESS"},
                    execution_id="exe_intent_1",
                    service_execution_id="svc_intent_1",
                    principal={"tenant_id": "42", "application_id": "app1", "actor_user_id": "u1"},
                    resource={"type": "SERVICE", "id": "svc-1", "actions": ["service.invoke"]},
                )
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    client = TestClient(app)
                    lookup = client.post(
                        "/internal/v1/execution-requests/lookup",
                        json={
                            "operation": "SERVICE_EXECUTION",
                            "idempotency_key": "idem-intent-1",
                            "request_digest": "sha256:" + "a" * 64,
                        },
                        headers=headers_lookup,
                    ).json()
        self.assertTrue(lookup.get("cancel_intent_recorded"))
        self.assertEqual(lookup.get("state"), "COMPLETED")


if __name__ == "__main__":
    unittest.main()
