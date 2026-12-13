"""Local real-TCP tests for F/G identity and authorization callbacks."""
from __future__ import annotations

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_api


class _CallbackHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        self.server.calls.append(self.path)
        if self.server.mode == "invalid_json":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"not-json")
            return
        if self.server.mode == "unavailable":
            self._write(503, {"error": "private callback failure"})
            return
        if self.path.endswith("identity/introspect"):
            payload = {
                "active": self.server.mode != "inactive",
                "principal_context": {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
            }
        elif self.path.endswith("authorization/check"):
            payload = {
                "decision": "DENY" if self.server.mode == "deny" else "ALLOW",
                "policy_revision": "fg-tcp-policy",
            }
        else:
            self._write(404, {"error": "not found"})
            return
        self._write(200, payload)

    def _write(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def log_message(self, *_):
        pass


class _CallbackServer(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls = []
        self.mode = "allow"


class FGCallbackTCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = _CallbackServer(("127.0.0.1", 0), _CallbackHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self.server.calls.clear()
        self.server.mode = "allow"
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "callback-tcp-token",
                "DE_FG_URL": self.base,
                "DE_FG_DOWNSTREAM": "rules",
                "NO_PROXY": "127.0.0.1,localhost",
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch("app.fg_api.flush_event_outbox")
        self.flush.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.flush.stop()
        self.env.stop()

    def headers(self, request_id="fg-callback-request-1"):
        return {
            "Authorization": "Bearer callback-tcp-token",
            "X-Delegation-Token": "fixture",
            "X-Invocation-Purpose": "application_configuration",
            "X-Request-ID": request_id,
        }

    def test_identity_and_authorization_run_over_real_tcp(self):
        response = self.client.post(
            "/internal/v1/services/discover",
            headers=self.headers(),
            json={"channel": "INTERNAL_APPLICATION"},
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertGreaterEqual(len(response.json()["items"]), 1)
        self.assertTrue(
            any(path.endswith("identity/introspect") for path in self.server.calls)
        )
        self.assertTrue(
            any(path.endswith("authorization/check") for path in self.server.calls)
        )

    def test_denied_callback_returns_no_discoverable_services(self):
        self.server.mode = "deny"
        response = self.client.post(
            "/internal/v1/services/discover",
            headers=self.headers("fg-callback-denied-1"),
            json={"channel": "INTERNAL_APPLICATION"},
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"items": [], "next_cursor": None})

    def test_inactive_and_invalid_callback_responses_are_denied(self):
        for mode, request_id in (
            ("inactive", "fg-callback-inactive-1"),
            ("invalid_json", "fg-callback-invalid-1"),
            ("unavailable", "fg-callback-unavailable-1"),
        ):
            self.server.mode = mode
            with self.subTest(mode=mode):
                response = self.client.post(
                    "/internal/v1/services/discover",
                    headers=self.headers(request_id),
                    json={"channel": "INTERNAL_APPLICATION"},
                )
            expected = (
                (401, "AUTHENTICATION_REQUIRED")
                if mode == "inactive"
                else (403, "AUTHORIZATION_DENIED")
            )
            self.assertEqual(response.status_code, expected[0], response.text)
            self.assertEqual(response.json()["error"]["code"], expected[1])
            self.assertNotIn("private", response.text)


if __name__ == "__main__":
    unittest.main()
