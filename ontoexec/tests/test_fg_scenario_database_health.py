"""Integrated business database health is read-only and fail-closed."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import scenario, upstream


class ScenarioDatabaseHealthTests(unittest.TestCase):
    @staticmethod
    def _create_tables(path, schema):
        with closing(sqlite3.connect(path)) as connection:
            for table, columns in schema.items():
                connection.execute(
                    f'CREATE TABLE "{table}"('
                    + ",".join(f'"{column}" TEXT' for column in columns)
                    + ")"
                )
            connection.commit()

    def test_missing_database_is_unavailable_without_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenario_db = Path(tmp) / "scenario.db"
            upstream_db = Path(tmp) / "upstream.db"
            with patch.object(scenario, "CSV_DB", scenario_db), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "UNAVAILABLE")
            self.assertFalse(scenario_db.exists())
            self.assertFalse(upstream_db.exists())

    def test_local_csv_schema_is_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "scenario.db"
            upstream_db = Path(tmp) / "missing-upstream.db"
            self._create_tables(database, scenario.CSV_TABLES)
            with patch.object(scenario, "CSV_DB", database), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "AVAILABLE")

    def test_upstream_database_takes_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            scenario_db = Path(tmp) / "scenario.db"
            upstream_db = Path(tmp) / "upstream.db"
            self._create_tables(
                upstream_db,
                {
                    scenario.UP_ENTITY_TABLE[entity]: set(mapping.values())
                    for entity, mapping in scenario.UP_PROPERTY_COLUMN.items()
                    if entity != "Document"
                },
            )
            with patch.object(scenario, "CSV_DB", scenario_db), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "AVAILABLE")

    def test_corrupt_or_missing_table_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "scenario.db"
            upstream_db = Path(tmp) / "missing-upstream.db"
            raw = b"business-database-private"
            database.write_bytes(raw)
            with patch.object(scenario, "CSV_DB", database), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "UNAVAILABLE")
            self.assertEqual(database.read_bytes(), raw)

            database.unlink()
            with closing(sqlite3.connect(database)) as connection:
                connection.execute("CREATE TABLE unrelated(id INTEGER)")
                connection.commit()
            with patch.object(scenario, "CSV_DB", database), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "UNAVAILABLE")

    def test_missing_one_required_business_table_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "scenario.db"
            upstream_db = Path(tmp) / "missing-upstream.db"
            schema = dict(scenario.CSV_TABLES)
            schema.pop("document")
            self._create_tables(database, schema)
            with patch.object(scenario, "CSV_DB", database), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "UNAVAILABLE")

    def test_required_business_columns_are_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "scenario.db"
            upstream_db = Path(tmp) / "missing-upstream.db"
            schema = dict(scenario.CSV_TABLES)
            schema["customer_order"] = ["order_id"]
            self._create_tables(database, schema)
            with patch.object(scenario, "CSV_DB", database), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ):
                self.assertEqual(scenario.database_status(), "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
