"""Upstream table diagnostics only accept existing safe identifiers."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import upstream


class UpstreamTableSafetyTests(unittest.TestCase):
    def test_existing_table_is_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "upstream.db"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute(
                    "CREATE TABLE work_centers(wc_id TEXT, name TEXT)"
                )
                connection.execute(
                    "INSERT INTO work_centers VALUES (?,?)",
                    ("WC1", "private-name"),
                )
            with patch.object(upstream, "UPSTREAM_DB", database), patch.object(
                upstream, "_ddl_blocks", return_value={}
            ):
                result = upstream.table_detail("work_centers", limit=5)
        self.assertTrue(result["available"])
        self.assertEqual(result["table"], "work_centers")
        self.assertEqual(result["row_count"], 1)

    def test_injection_and_unknown_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "upstream.db"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute(
                    "CREATE TABLE work_centers(wc_id TEXT)"
                )
            with patch.object(upstream, "UPSTREAM_DB", database):
                for name in (
                    'work_centers" OR 1=1 --',
                    "work centers",
                    "missing_table",
                ):
                    with self.subTest(name=name):
                        result = upstream.table_detail(name, limit=5)
                        self.assertFalse(result["available"])
                        self.assertNotIn("rows", result)

    def test_database_enumerated_quote_table_is_escaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "upstream.db"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute('CREATE TABLE "name""quote"(id TEXT)')
                connection.execute('INSERT INTO "name""quote" VALUES (?)', ("1",))
            with patch.object(upstream, "UPSTREAM_DB", database):
                counts = upstream._counts()
        self.assertEqual(counts["table_counts"]['name"quote'], 1)

    def test_status_does_not_expose_absolute_root_path(self):
        with patch.object(upstream, "_unpacked", return_value=None):
            result = upstream.status()
        self.assertFalse(result["available"])
        encoded = str(result)
        self.assertNotIn("C:\\", encoded)
        self.assertNotIn("D:\\", encoded)
        self.assertEqual(result["reason"], "未找到上游材料目录")

    def test_direct_table_detail_rejects_non_positive_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "upstream.db"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute("CREATE TABLE work_centers(wc_id TEXT)")
            with patch.object(upstream, "UPSTREAM_DB", database):
                for limit in (-1, 0):
                    with self.subTest(limit=limit):
                        result = upstream.table_detail("work_centers", limit)
                        self.assertFalse(result["available"])
                        self.assertEqual(result["reason"], "limit 必须为正整数")


if __name__ == "__main__":
    unittest.main()
