"""R19: repeatable validation fixtures for F/G ↔ D/E rules mode."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.errors import DeError
from app.fg_support import (
    FG_REPLENISHMENT_GAP_V11,
    calculate_so1002_table,
    evaluate_so1002_rule,
    validate_service_arguments,
)


class ValidationFixtureTests(unittest.TestCase):
    def test_low_quantity_has_zero_chip_gap(self):
        table = calculate_so1002_table(5)
        self.assertIn("原始缺口0", table["summary"])
        chip_row = table["rows"][0]
        self.assertEqual(chip_row[0], "芯片")
        self.assertEqual(chip_row[3], "0")

    def test_unknown_order_rejected(self):
        with self.assertRaises(DeError) as result:
            evaluate_so1002_rule({"order_id": "SO1999", "target_quantity": 350})
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_service_input_schema_rejects_unknown_order(self):
        with self.assertRaises(DeError) as result:
            validate_service_arguments(
                FG_REPLENISHMENT_GAP_V11,
                {"order_id": "SO1999", "target_quantity": 350},
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_service_input_schema_rejects_so1003_for_replenishment(self):
        """R19 v1.134: SO1003 is a separate integrated order; not in replenishment-gap enum."""
        with self.assertRaises(DeError) as result:
            validate_service_arguments(
                FG_REPLENISHMENT_GAP_V11,
                {"order_id": "SO1003", "target_quantity": 120},
            )
        self.assertEqual(result.exception.code, "INVALID_REQUEST")

    def test_so1002_multi_material_rows_at_target_350(self):
        """R19-β: 多物料合成表（芯片/电路板/外壳/测试套件）与 Go SO1002 链对齐。"""
        table = calculate_so1002_table(350)
        self.assertEqual(len(table["rows"]), 4)
        names = [row[0] for row in table["rows"]]
        self.assertEqual(names, ["芯片", "电路板", "外壳", "测试套件"])
        self.assertIn("336.6", table["summary"])
        chip_gap = float(table["rows"][0][3])
        self.assertGreater(chip_gap, float(table["rows"][1][3]))


if __name__ == "__main__":
    unittest.main()