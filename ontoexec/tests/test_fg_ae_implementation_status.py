from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/validate-fg-ae-implementation-status.py"
SPEC = importlib.util.spec_from_file_location("fg_ae_implementation_status", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class FGXImplementationStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.contract = json.loads(
            (ROOT / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8")
        )
        self.routes = validator.collect_routes(ROOT / "ontoexec/app/fg_api.py")

    def test_contract_routes_and_evidence_are_consistent(self) -> None:
        self.assertEqual(validator.validate(self.contract, self.routes), [])

    def test_local_status_requires_provider_route(self) -> None:
        contract = copy.deepcopy(self.contract)
        operation = contract["paths"]["/internal/v1/services/discover"]["post"]
        operation["x-implementation-status"] = (
            validator.STATUS_LOCAL
        )
        routes = set(self.routes)
        routes.remove(("POST", "/internal/v1/services/discover"))

        errors = validator.validate(contract, routes)

        self.assertIn(
            "FGX_05: provider route not found in fg_api.py",
            errors,
        )

    def test_local_status_rejects_missing_evidence(self) -> None:
        contract = copy.deepcopy(self.contract)
        operation = contract["paths"]["/internal/v1/services/discover"]["post"]
        operation["x-local-evidence"] = [
            "ontoexec/tests/test_missing_fgx03_evidence.py"
        ]

        errors = validator.validate(contract, self.routes)

        self.assertIn(
            "FGX_05: missing local evidence "
            "ontoexec/tests/test_missing_fgx03_evidence.py",
            errors,
        )


if __name__ == "__main__":
    unittest.main()
