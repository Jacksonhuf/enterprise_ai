"""Trusted principal identity fields are valid and application-bound."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.errors import DeError
from app.fg_support import (
    require_application_principal,
    validate_principal_context,
)


VALID = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
    "application_release_id": "release1",
    "turn_id": "turn1",
}


class PrincipalIdentityContractTests(unittest.TestCase):
    def test_valid_principal_and_execution_application_binding(self):
        validate_principal_context(VALID)
        require_application_principal(VALID)

    def test_invalid_tenant_actor_or_optional_ids_are_denied(self):
        cases = (
            {**VALID, "tenant_id": 42},
            {**VALID, "tenant_id": "0"},
            {**VALID, "tenant_id": "01"},
            {**VALID, "tenant_id": "abc"},
            {**VALID, "tenant_id": "18446744073709551616"},
            {**VALID, "actor_user_id": 1},
            {**VALID, "actor_user_id": ""},
            {**VALID, "actor_user_id": "x" * 129},
            {**VALID, "application_id": []},
            {**VALID, "application_release_id": 1},
            {**VALID, "turn_id": "x" * 129},
        )
        for principal in cases:
            with self.subTest(principal=principal), self.assertRaises(DeError) as result:
                validate_principal_context(principal)
            self.assertEqual(result.exception.code, "AUTHENTICATION_REQUIRED")

    def test_execution_requires_application_id(self):
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
        }
        validate_principal_context(principal)
        with self.assertRaises(DeError) as result:
            require_application_principal(principal)
        self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")


if __name__ == "__main__":
    unittest.main()
