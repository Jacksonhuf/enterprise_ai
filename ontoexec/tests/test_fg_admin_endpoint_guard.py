"""Destructive evidence purge is disabled by default and bounded."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api import app


class AdminEndpointGuardTests(unittest.TestCase):
    def test_service_management_is_denied_by_default(self):
        requests = (
            ("/e/v1/services", {"service_id": "svc.test.denied"}),
            ("/e/v1/services/svc.test.denied/versions/1.0.0/publish", {"channel": "c1"}),
            ("/e/v1/services/svc.test.denied/versions/1.0.0/deprecate", None),
            ("/e/v1/services/svc.test.denied/versions/1.0.0/retire", {}),
        )
        with patch.dict(os.environ, {"DE_ADMIN": "0"}, clear=False):
            client = TestClient(app)
            for path, body in requests:
                with self.subTest(path=path):
                    kwargs = {"json": body} if body is not None else {}
                    response = client.post(path, **kwargs)
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(
                        response.json()["detail"]["error"]["code"],
                        "AUTHORIZATION_DENIED",
                    )

    def test_service_define_runs_after_admin_guard(self):
        for value in ("1", "true", "yes"):
            with self.subTest(value=value), patch.dict(
                os.environ,
                {"DE_ADMIN": value},
                clear=False,
            ), patch(
                "app.api.e.define",
                return_value={"service_id": "svc.test.allowed", "version": "1.0.0"},
            ) as define:
                response = TestClient(app).post(
                    "/e/v1/services",
                    json={"service_id": "svc.test.allowed"},
                )
            self.assertEqual(response.status_code, 200)
            define.assert_called_once()

    def test_purge_is_denied_by_default(self):
        with patch.dict(os.environ, {"DE_ADMIN": "0"}, clear=False):
            response = TestClient(app).post(
                "/admin/evidence/purge",
                params={"days": 0},
            )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["error"]["code"], "AUTHORIZATION_DENIED")

    def test_purge_rejects_negative_and_oversized_retention(self):
        with patch.dict(os.environ, {"DE_ADMIN": "1"}, clear=False):
            client = TestClient(app)
            for days in (-1, 3651):
                with self.subTest(days=days):
                    response = client.post(
                        "/admin/evidence/purge",
                        params={"days": days},
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(
                        response.json()["detail"]["error"]["code"],
                        "INVALID_REQUEST",
                    )

    def test_purge_runs_only_after_guard_passes(self):
        with patch.dict(os.environ, {"DE_ADMIN": "1"}, clear=False), patch(
            "app.d3.purge",
            return_value={"retain_days": 30, "cutoff": "x", "removed": 0},
        ) as purge:
            response = TestClient(app).post(
                "/admin/evidence/purge",
                params={"days": 30},
            )
        self.assertEqual(response.status_code, 200)
        purge.assert_called_once_with(30)

    def test_invalid_native_boolean_switches_fail_startup(self):
        for name in ("DE_ADMIN", "DE_DEV"):
            with self.subTest(name=name), patch.dict(
                os.environ,
                {name: "sometimes"},
                clear=False,
            ), self.assertRaisesRegex(ValueError, name):
                __import__("app.api", fromlist=["_startup"])._startup()


if __name__ == "__main__":
    unittest.main()
