"""Every formal F/G error code is constructible and explicitly mapped."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_api
from app.errors import DeError


class FormalErrorCodeTests(unittest.TestCase):
    def test_all_formal_codes_are_registered_and_mapped(self):
        expected = {
            "INVALID_REQUEST": 400,
            "AUTHENTICATION_REQUIRED": 401,
            "AUTHORIZATION_DENIED": 403,
            "ASSET_UNAVAILABLE": 404,
            "VERSION_INCOMPATIBLE": 409,
            "CAPABILITY_UNAVAILABLE": 503,
            "EXECUTION_ERROR": 502,
            "RESOURCE_LIMIT_EXCEEDED": 429,
            "INTERNAL_ERROR": 500,
            "IDEMPOTENCY_CONFLICT": 409,
            "EXECUTION_TIMEOUT": 504,
            "CANCELLATION_NOT_SUPPORTED": 409,
            "REFERENCE_NOT_READY": 409,
        }
        self.assertEqual(fg_api._FORMAL_ERROR_CODES, set(expected))
        for code, status in expected.items():
            with self.subTest(code=code):
                error = DeError(code, "controlled message")
                self.assertEqual(fg_api._error_status(error.code), status)
                self.assertEqual(
                    error.retryable,
                    code in {
                        "EXECUTION_ERROR",
                        "RESOURCE_LIMIT_EXCEEDED",
                        "EXECUTION_TIMEOUT",
                        "INTERNAL_ERROR",
                    },
                )


if __name__ == "__main__":
    unittest.main()
