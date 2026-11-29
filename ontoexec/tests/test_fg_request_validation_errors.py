"""F/G FastAPI body validation errors use the 400 protocol envelope."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, RefResolver
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fg_api import app

ROOT = Path(__file__).resolve().parents[2]
SPEC = json.loads(
    (ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8")
)


class RequestValidationErrorTests(unittest.TestCase):
    def assert_error_envelope(self, body):
        errors = list(
            Draft202012Validator(
                SPEC["components"]["schemas"]["ErrorEnvelope"],
                resolver=RefResolver.from_schema(SPEC),
                format_checker=FormatChecker(),
            ).iter_errors(body)
        )
        self.assertEqual(errors, [], [error.message for error in errors])

    def test_missing_json_body_is_safe_invalid_request(self):
        response = TestClient(app).post("/internal/v1/assets/context")
        self.assertEqual(response.status_code, 400, response.text)
        body = response.json()
        self.assertRegex(body["request_id"], r"^request_[0-9a-f]{32}$")
        self.assertEqual(response.headers["X-Request-ID"], body["request_id"])
        self.assertEqual(
            body["error"],
            {
                "code": "INVALID_REQUEST",
                "message": "Request validation failed",
                "retryable": False,
            },
        )
        self.assert_error_envelope(body)

    def test_malformed_or_wrong_shape_body_does_not_echo_input(self):
        for raw in ('{"private":"unfinished"', '["private-array"]'):
            with self.subTest(raw=raw):
                response = TestClient(app).post(
                    "/internal/v1/assets/context",
                    content=raw,
                    headers={"Content-Type": "application/json"},
                )
            self.assertEqual(response.status_code, 400, response.text)
            self.assertEqual(
                response.json()["error"]["code"],
                "INVALID_REQUEST",
            )
            self.assertNotIn("private", response.text)
            self.assert_error_envelope(response.json())

    def test_error_request_id_preserves_valid_and_replaces_invalid_header(self):
        valid = TestClient(app).post(
            "/internal/v1/assets/context",
            headers={"X-Request-ID": "safe_request-1"},
        )
        self.assertEqual(valid.status_code, 400, valid.text)
        self.assertEqual(valid.headers["X-Request-ID"], "safe_request-1")
        self.assertEqual(valid.json()["request_id"], "safe_request-1")
        self.assert_error_envelope(valid.json())

        invalid = TestClient(app).post(
            "/internal/v1/assets/context",
            headers={"X-Request-ID": "private value!"},
        )
        self.assertEqual(invalid.status_code, 400, invalid.text)
        self.assertNotIn("private value", invalid.text)
        self.assertNotEqual(
            invalid.headers["X-Request-ID"],
            "private value!",
        )
        self.assertEqual(
            invalid.headers["X-Request-ID"],
            invalid.json()["request_id"],
        )
        self.assert_error_envelope(invalid.json())


if __name__ == "__main__":
    unittest.main()
