"""Local CSV scenario rebuilds replace an existing database only after success."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import scenario


class ScenarioBuildAtomicTests(unittest.TestCase):
    def _old_database(self, path: Path) -> None:
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TABLE old_marker(value TEXT)")
            connection.execute(
                "INSERT INTO old_marker VALUES ('preserved')"
            )
            connection.commit()

    def test_failed_csv_rebuild_preserves_old_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            raw.mkdir()
            (raw / "customer_orders.csv").write_text(
                "order_id\nSO-1\n",
                encoding="utf-8",
            )
            database = root / "scenario.db"
            self._old_database(database)
            with patch.object(scenario, "CSV_DB", database), patch.object(
                scenario,
                "RAW_DIR",
                raw,
            ), patch.object(
                scenario.csv,
                "DictReader",
                side_effect=RuntimeError("fixture read failed"),
            ):
                with self.assertRaisesRegex(RuntimeError, "fixture read failed"):
                    scenario.build(force=True)

            with closing(sqlite3.connect(database)) as connection:
                value = connection.execute(
                    "SELECT value FROM old_marker"
                ).fetchone()[0]
            self.assertEqual(value, "preserved")
            self.assertEqual(list(root.glob("scenario-*.tmp.db")), [])

    def test_successful_csv_rebuild_replaces_old_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "raw"
            raw.mkdir()
            (raw / "customer_orders.csv").write_text(
                "order_id\nSO-7\n",
                encoding="utf-8",
            )
            database = root / "scenario.db"
            self._old_database(database)
            with patch.object(scenario, "CSV_DB", database), patch.object(
                scenario,
                "RAW_DIR",
                raw,
            ):
                counts = scenario.build(force=True)

            self.assertEqual(counts["customer_order"], 1)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT order_id FROM customer_order"
                    ).fetchone()[0],
                    "SO-7",
                )
                old = connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='old_marker'"
                ).fetchone()
            self.assertIsNone(old)


if __name__ == "__main__":
    unittest.main()
