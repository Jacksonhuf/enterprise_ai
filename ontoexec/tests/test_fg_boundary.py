"""Boundary tests: no simulated C2/G1 or business data is started."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fg_api import app, rule_only, FGAuthorization
from app.errors import DeError
from starlette.requests import Request


class BoundaryTests(unittest.TestCase):
    def test_unsigned_request_is_denied_before_execution(self):
        request = Request({"type": "http", "method": "POST", "path": "/internal/v1/executions", "headers": []})
        with self.assertRaises(DeError) as result:
            FGAuthorization(request)
        self.assertEqual(result.exception.code, "AUTHENTICATION_REQUIRED")

    def test_no_mock_or_demo_routes(self):
        paths = {r.path for r in app.routes}
        self.assertFalse(any(p.startswith(("/mock", "/demo", "/dev")) for p in paths))
        self.assertNotIn("/g/v1/decide", paths)

    def test_fg_internal_routes_registered(self):
        paths = {r.path for r in app.routes}
        for required in (
            "/internal/v1/references/validate",
            "/internal/v1/executions/{execution_id}/evidence",
        ):
            self.assertIn(required, paths)
        for removed in (
            "/internal/v1/assets/discover",
            "/internal/v1/assets/context",
            "/internal/v1/resources/{id}/content-projection",
        ):
            self.assertNotIn(removed, paths)

    def test_pure_rule_inputs(self):
        rule_only("BASIC_RULE", {"rule_ref": "rule.moq.min_batch",
                                 "inputs": {"qty": 5, "min_batch": 10}})

    def test_missing_input_is_not_defaulted(self):
        with self.assertRaises(DeError) as result:
            rule_only("BASIC_RULE", {"rule_ref": "rule.moq.min_batch", "inputs": {"qty": 5}})
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_downstream_capabilities_are_unavailable(self):
        for capability in ("RELATIONAL_SEMANTIC_QUERY", "BASIC_METRIC", "GRAPH_QUERY", "DOCUMENT_RETRIEVAL"):
            with self.subTest(capability=capability), self.assertRaises(DeError) as result:
                rule_only(capability, {})
            self.assertEqual(result.exception.code, "CAPABILITY_UNAVAILABLE")

    def test_unknown_rules_are_not_executed(self):
        with self.assertRaises(DeError):
            rule_only("BASIC_RULE", {"rule_ref": "rule.unknown", "inputs": {}})

    def test_non_finite_or_negative_inputs_rejected(self):
        for value in (float("nan"), float("inf"), -1, True, "5"):
            with self.subTest(value=value), self.assertRaises(DeError):
                rule_only("BASIC_RULE", {"rule_ref": "rule.moq.min_batch",
                                         "inputs": {"qty": value, "min_batch": 2}})


if __name__ == "__main__":
    unittest.main()
