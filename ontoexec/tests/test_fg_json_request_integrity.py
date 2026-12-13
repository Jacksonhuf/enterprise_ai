"""Request JSON rejects Python-only NaN and Infinity constants recursively."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.errors import DeError
from app.fg_support import REFERENCE_VALIDATION_REQUEST, validate_request_body


class JSONRequestIntegrityTests(unittest.TestCase):
    def test_nonfinite_numbers_are_rejected_recursively(self):
        bodies = (
            (
                REFERENCE_VALIDATION_REQUEST,
                {
                    "references": [
                        {
                            "kind": "ASSET",
                            "id": "asset-1",
                            "version": "v1",
                            "nested": float("inf"),
                        }
                    ],
                    "draft_revision": "draft-1",
                    "purpose": "APPLICATION_RELEASE",
                },
                "ReferenceValidationRequest",
            ),
        )
        for validator, body, contract in bodies:
            with self.subTest(contract=contract), self.assertRaises(DeError) as result:
                validate_request_body(validator, body, contract)
            self.assertEqual(result.exception.code, "INVALID_REQUEST")
            self.assertIn("path", result.exception.detail)

    def test_excessive_nesting_is_rejected_without_recursion_error(self):
        value = "leaf"
        for _ in range(65):
            value = [value]
        with self.assertRaises(DeError) as result:
            validate_request_body(
                REFERENCE_VALIDATION_REQUEST,
                {
                    "references": [
                        {"kind": "SERVICE", "id": value, "version": "v1"}
                    ],
                    "draft_revision": "draft-1",
                    "purpose": "APPLICATION_RELEASE",
                },
                "ReferenceValidationRequest",
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")
        self.assertLessEqual(len(result.exception.detail["path"]), 256)


if __name__ == "__main__":
    unittest.main()
