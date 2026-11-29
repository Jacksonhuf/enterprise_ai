"""Platform SQLite connections must be closed after each transaction."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import scenario, store, upstream


class StoreLifecycleTests(unittest.TestCase):
    def test_transaction_rolls_back_before_closing(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "platform.db"
            with patch.object(store, "PLATFORM_DB", database):
                store.init()
                with self.assertRaisesRegex(RuntimeError, "rollback"):
                    with store.transaction() as connection:
                        connection.execute(
                            "INSERT INTO de_service VALUES (?,?,?,?,?)",
                            ("svc_rollback", "v1", "{}", "REGISTERED", "now"),
                        )
                        raise RuntimeError("rollback")
                self.assertIsNone(store.get_service("svc_rollback", "v1"))

    def test_connections_close_so_database_can_be_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "platform.db"
            with patch.object(store, "PLATFORM_DB", database):
                store.init()
                store.save_execution(
                    {
                        "execution_id": "exe_close",
                        "task_id": "task_close",
                        "capability_type": "BASIC_RULE",
                        "capability_version": "1.0.0",
                        "status": "SUCCESS",
                        "duration_ms": 1,
                        "created_at": "2026-11-28T00:00:00Z",
                    }
                )
                self.assertEqual(store.get_execution("exe_close")["status"], "SUCCESS")
                database.unlink()
            self.assertFalse(database.exists())

    def test_scenario_connection_closes(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "scenario.db"
            with patch.object(scenario, "CSV_DB", database), patch.object(
                upstream, "UPSTREAM_DB", Path(tmp) / "missing-upstream.db"
            ):
                with scenario.transaction() as connection:
                    connection.execute("CREATE TABLE sample(id TEXT)")
                self.assertTrue(database.exists())
                database.unlink()
            self.assertFalse(database.exists())

    def test_upstream_connection_closes(self):
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / "upstream.db"
            with patch.object(upstream, "UPSTREAM_DB", database):
                with upstream.transaction() as connection:
                    connection.execute("CREATE TABLE sample(id TEXT)")
                self.assertTrue(database.exists())
                database.unlink()
            self.assertFalse(database.exists())


if __name__ == "__main__":
    unittest.main()
