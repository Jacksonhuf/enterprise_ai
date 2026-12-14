"""Every F/G HTTP response carries a safe X-Request-ID header."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fg_api import app


class RequestIDResponseHeaderTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_valid_success_and_error_ids_are_echoed(self):
        for path in ("/healthz", "/internal/v1/operations/status"):
            with self.subTest(path=path):
                response = self.client.get(
                    path,
                    headers={"X-Request-ID": "request-header-1"},
                )
                self.assertEqual(
                    response.headers["X-Request-ID"],
                    "request-header-1",
                )

    def test_missing_or_invalid_ids_are_replaced_safely(self):
        for value in (None, "bad id!"):
            headers = {} if value is None else {"X-Request-ID": value}
            with self.subTest(value=value):
                response = self.client.get("/healthz", headers=headers)
            self.assertRegex(
                response.headers["X-Request-ID"],
                r"^request_[0-9a-f]{32}$",
            )
            self.assertNotIn("bad id", response.text)


if __name__ == "__main__":
    unittest.main()
