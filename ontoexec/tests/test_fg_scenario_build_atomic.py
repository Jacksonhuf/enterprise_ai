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

from app import bootstrap, scenario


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

    def test_scenario_definition_upgrade_preserves_published_status(self):
        def service_record(*_args, **_kwargs):
            return ({
                "service_id": "svc.scenario.rush-insert",
                "version": "1.0.0",
                "input_schema": {"type": "object", "properties": {}},
            }, "PUBLISHED")

        with patch.object(
            bootstrap.store,
            "get_service_record",
            side_effect=service_record,
        ), patch.object(
            bootstrap.store,
            "save_service",
        ) as save, patch.object(
            bootstrap.store,
            "set_service_status",
        ) as set_status:
            bootstrap._upgrade_scenario_defs()

        self.assertEqual(save.call_count, 4)
        self.assertEqual(set_status.call_count, 4)
        for call in set_status.call_args_list:
            self.assertEqual(call.args[2], "PUBLISHED")


if __name__ == "__main__":
    unittest.main()
