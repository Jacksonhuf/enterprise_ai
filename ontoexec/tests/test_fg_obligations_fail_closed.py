"""G1 obligations must be pushed down or the execution must fail closed."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.d1 import apply_obligations
from app.errors import DeError


BODY = {
    "query_ir": {
        "entity_type": "Inventory",
        "filters": [],
    }
}


class ObligationFailClosedTests(unittest.TestCase):
    def test_valid_row_filter_is_pushed_down(self):
        payload, skipped = apply_obligations(
            BODY,
            [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
        )

        self.assertEqual(skipped, [])
        self.assertEqual(
            payload["query_ir"]["filters"],
            [
                {
                    "property": "plantId",
                    "operator": "in",
                    "value": ["PLANT1"],
                }
            ],
        )

    def test_unsupported_obligation_type_denies(self):
        with self.assertRaises(DeError) as result:
            apply_obligations(
                BODY,
                [{"type": "COLUMN_MASK", "scope": {"plantId": ["PLANT1"]}}],
            )
        self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")
        self.assertEqual(
            result.exception.detail["reason"],
            "unsupported_obligation",
        )

    def test_unknown_property_and_malformed_scope_deny(self):
        cases = (
            (
                {"type": "ROW_FILTER", "scope": {"unknownProperty": ["x"]}},
                "unsupported_property",
            ),
            (
                {"type": "ROW_FILTER", "scope": {"plantId": "PLANT1"}},
                "invalid_scope_values",
            ),
            (
                {"type": "ROW_FILTER", "scope": []},
                "invalid_scope",
            ),
        )
        for obligation, reason in cases:
            with self.subTest(obligation=obligation), self.assertRaises(
                DeError
            ) as result:
                apply_obligations(BODY, [obligation])
            self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")
            self.assertEqual(result.exception.detail["reason"], reason)

    def test_unsupported_existing_filter_operator_denies(self):
        payload = {
            "query_ir": {
                "entity_type": "Inventory",
                "filters": [
                    {
                        "property": "plantId",
                        "operator": "contains",
                        "value": "PLANT1",
                    }
                ],
            }
        }
        with self.assertRaises(DeError) as result:
            apply_obligations(
                payload,
                [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
            )
        self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")
        self.assertEqual(
            result.exception.detail["reason"],
            "unsupported_filter_operator",
        )

    def test_empty_scope_and_empty_intersection_deny(self):
        with self.assertRaises(DeError) as empty_scope:
            apply_obligations(
                BODY,
                [{"type": "ROW_FILTER", "scope": {"plantId": []}}],
            )
        self.assertEqual(empty_scope.exception.code, "AUTHORIZATION_DENIED")
        self.assertEqual(
            empty_scope.exception.detail["reason"],
            "empty_scope_values",
        )

        payload = {
            "query_ir": {
                "entity_type": "Inventory",
                "filters": [{
                    "property": "plantId",
                    "operator": "in",
                    "value": ["PLANT2"],
                }],
            }
        }
        with self.assertRaises(DeError) as no_intersection:
            apply_obligations(
                payload,
                [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
            )
        self.assertEqual(no_intersection.exception.code, "AUTHORIZATION_DENIED")
        self.assertEqual(
            no_intersection.exception.detail["reason"],
            "empty_filter_intersection",
        )

    def test_existing_eq_filter_outside_scope_denies_without_rewriting(self):
        payload = {
            "query_ir": {
                "entity_type": "Inventory",
                "filters": [{
                    "property": "plantId",
                    "operator": "eq",
                    "value": "PLANT2",
                }],
            }
        }
        before = {
            "query_ir": {
                **payload["query_ir"],
                "filters": [dict(payload["query_ir"]["filters"][0])],
            }
        }
        with self.assertRaises(DeError) as result:
            apply_obligations(
                payload,
                [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
            )
        self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")
        self.assertEqual(
            result.exception.detail["reason"],
            "empty_filter_intersection",
        )
        self.assertEqual(payload, before)

    def test_existing_eq_filter_inside_scope_is_preserved(self):
        payload = {
            "query_ir": {
                "entity_type": "Inventory",
                "filters": [{
                    "property": "plantId",
                    "operator": "eq",
                    "value": "PLANT1",
                }],
            }
        }
        scoped, skipped = apply_obligations(
            payload,
            [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
        )
        self.assertEqual(skipped, [])
        self.assertEqual(
            scoped["query_ir"]["filters"],
            [{
                "property": "plantId",
                "operator": "eq",
                "value": "PLANT1",
            }],
        )

    def test_all_same_property_filters_are_intersected(self):
        payload = {
            "query_ir": {
                "entity_type": "Inventory",
                "filters": [
                    {
                        "property": "plantId",
                        "operator": "eq",
                        "value": "PLANT1",
                    },
                    {
                        "property": "plantId",
                        "operator": "eq",
                        "value": "PLANT2",
                    },
                ],
            }
        }
        with self.assertRaises(DeError) as result:
            apply_obligations(
                payload,
                [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
            )
        self.assertEqual(result.exception.code, "AUTHORIZATION_DENIED")
        self.assertEqual(
            result.exception.detail["reason"],
            "empty_filter_intersection",
        )

    def test_failed_intersection_does_not_partially_mutate_input(self):
        payload = {
            "query_ir": {
                "entity_type": "Inventory",
                "filters": [
                    {
                        "property": "plantId",
                        "operator": "in",
                        "value": ["PLANT1", "PLANT2"],
                    },
                    {
                        "property": "plantId",
                        "operator": "in",
                        "value": ["PLANT2"],
                    },
                ],
            }
        }
        before = {
            "query_ir": {
                **payload["query_ir"],
                "filters": [
                    dict(item) for item in payload["query_ir"]["filters"]
                ],
            }
        }
        before["query_ir"]["filters"][0]["value"] = ["PLANT1", "PLANT2"]
        before["query_ir"]["filters"][1]["value"] = ["PLANT2"]
        with self.assertRaises(DeError) as result:
            apply_obligations(
                payload,
                [{"type": "ROW_FILTER", "scope": {"plantId": ["PLANT1"]}}],
            )
        self.assertEqual(
            result.exception.detail["reason"],
            "empty_filter_intersection",
        )
        self.assertEqual(payload, before)


if __name__ == "__main__":
    unittest.main()
