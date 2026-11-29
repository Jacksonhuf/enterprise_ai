"""Upstream SQL parser only emits safe quoted identifiers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import upstream


class UpstreamSQLSafetyTests(unittest.TestCase):
    def test_safe_columns_and_primary_key_are_parsed(self):
        columns, primary_key = upstream._columns(
            "id TEXT,\n"
            "customer_name VARCHAR(100),\n"
            "PRIMARY KEY (id, customer_name)"
        )
        self.assertEqual(
            columns,
            [("id", "TEXT"), ("customer_name", "TEXT")],
        )
        self.assertEqual(primary_key, "id, customer_name")

    def test_unsafe_column_or_primary_key_is_rejected(self):
        for block in (
            'bad" TEXT',
            "id TEXT,\nPRIMARY KEY (id); DROP TABLE x",
            "id TEXT,\nPRIMARY KEY (bad\"column)",
        ):
            with self.subTest(block=block):
                with self.assertRaisesRegex(ValueError, "不安全"):
                    upstream._columns(block)


if __name__ == "__main__":
    unittest.main()
