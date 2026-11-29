"""Invalid service identity and delegation use the formal 401 envelope."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_api


HEADERS = {
    "Authorization": "Bearer authentication-token",
    "X-Delegation-Token": "fixture",
    "X-Invocation-Purpose": "application_turn",
    "X-Request-ID": "authentication-request-1",
}
BODY = {
    "asset_refs": [{"asset_id": "inventory-policy"}],
    "level": "SUMMARY",
}


class AuthenticationRequiredTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "authentication-token",
                "DE_FG_URL": "http://identity.invalid",
                "DE_FG_DOWNSTREAM": "rules",
            },
            clear=False,
        )
        self.env.start()
        self.flush = patch(
            "app.fg_api.flush_event_outbox",
            return_value=None,
        )
        self.flush.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.flush.stop()
        self.env.stop()

    def test_invalid_service_credential_and_purpose_are_401(self):
        cases = (
            (
                "service",
                {**HEADERS, "Authorization": "Bearer wrong-token"},
            ),
            (
                "missing-purpose",
                {
                    key: value
                    for key, value in HEADERS.items()
                    if key != "X-Invocation-Purpose"
                },
            ),
            (
                "wrong-purpose",
                {**HEADERS, "X-Invocation-Purpose": "execution_cancel"},
            ),
        )
        for name, headers in cases:
            with self.subTest(case=name), patch(
                "app.fg_api.httpx.post",
                side_effect=AssertionError("callback must not be called"),
            ):
                response = self.client.post(
                    "/internal/v1/assets/context",
                    headers=headers,
                    json=BODY,
                )
            self.assertEqual(response.status_code, 401, response.text)
            self.assertEqual(
                set(response.json()["error"]),
                {"code", "message", "retryable"},
            )
            self.assertEqual(
                response.json()["error"]["code"],
                "AUTHENTICATION_REQUIRED",
            )
            self.assertFalse(response.json()["error"]["retryable"])
            self.assertEqual(
                response.json()["request_id"],
                headers["X-Request-ID"],
            )

    def test_inactive_introspection_is_401(self):
        def callback(url, **kwargs):
            self.assertEqual(
                kwargs["headers"]["X-Request-ID"],
                HEADERS["X-Request-ID"],
            )
            return httpx.Response(
                200,
                json={
                    "active": False,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                },
                request=httpx.Request("POST", url),
            )

        with patch("app.fg_api.httpx.post", side_effect=callback):
            response = self.client.post(
                "/internal/v1/assets/context",
                headers=HEADERS,
                json=BODY,
            )
        self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(
            response.json()["error"]["code"],
            "AUTHENTICATION_REQUIRED",
        )

    def test_malformed_trusted_principal_is_401(self):
        cases = (
            {
                "tenant_id": "0",
                "actor_user_id": "u1",
                "application_id": "app1",
            },
            {
                "tenant_id": "42",
                "actor_user_id": "",
                "application_id": "app1",
            },
            {
                "tenant_id": "42",
                "actor_user_id": "u1",
                "application_id": [],
            },
        )
        for principal in cases:
            def callback(url, **kwargs):
                return httpx.Response(
                    200,
                    json={
                        "active": True,
                        "principal_context": principal,
                    },
                    request=httpx.Request("POST", url),
                )

            with self.subTest(principal=principal), patch(
                "app.fg_api.httpx.post",
                side_effect=callback,
            ):
                response = self.client.post(
                    "/internal/v1/assets/context",
                    headers=HEADERS,
                    json=BODY,
                )
            self.assertEqual(response.status_code, 401, response.text)
            self.assertEqual(
                response.json()["error"]["code"],
                "AUTHENTICATION_REQUIRED",
            )

    def test_identity_and_authorization_callbacks_reuse_request_id(self):
        seen = []

        def callback(url, **kwargs):
            seen.append((url, kwargs["headers"]["X-Request-ID"]))
            payload = (
                {
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                }
                if url.endswith("identity/introspect")
                else {
                    "decision": "ALLOW",
                    "policy_revision": "p1",
                }
            )
            return httpx.Response(
                200,
                json=payload,
                request=httpx.Request("POST", url),
            )

        with patch("app.fg_api.httpx.post", side_effect=callback):
            response = self.client.post(
                "/internal/v1/assets/discover",
                headers=HEADERS,
                json={},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(
            any(url.endswith("identity/introspect") for url, _ in seen)
        )
        self.assertTrue(
            any(url.endswith("authorization/check") for url, _ in seen)
        )
        self.assertTrue(
            all(
                request_id == HEADERS["X-Request-ID"]
                for _, request_id in seen
            ),
            seen,
        )


if __name__ == "__main__":
    unittest.main()
