"""Caller correlation cannot contradict trusted delegation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.errors import DeError
from app.fg_support import validate_correlation_binding


PRINCIPAL = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
    "application_release_id": "release-1",
    "turn_id": "turn-1",
}


class CorrelationBindingTests(unittest.TestCase):
    def test_matching_or_unspecified_trusted_fields_are_accepted(self):
        validate_correlation_binding(
            PRINCIPAL,
            {
                "turn_id": "turn-1",
                "application_release_id": "release-1",
                "assistant_message_id": "message-1",
                "tool_call_id": "tool-1",
            },
        )
        validate_correlation_binding(
            {"tenant_id": "42", "actor_user_id": "u1"},
            {"turn_id": "caller-turn", "application_release_id": "caller-release"},
        )

    def test_mismatched_turn_or_release_is_denied(self):
        for field in ("turn_id", "application_release_id"):
            correlation = {
                "turn_id": "turn-1",
                "application_release_id": "release-1",
            }
            correlation[field] = "forged"
            with self.subTest(field=field), self.assertRaises(DeError) as result:
                validate_correlation_binding(PRINCIPAL, correlation)
            self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")


if __name__ == "__main__":
    unittest.main()
