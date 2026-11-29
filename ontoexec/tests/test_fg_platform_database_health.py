"""Platform database health is read-only and requires the DE schema."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import store


class PlatformDatabaseHealthTests(unittest.TestCase):
    def test_missing_database_is_unavailable_without_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "platform.db"
            with patch.object(store, "PLATFORM_DB", path):
                self.assertEqual(store.database_status(), "UNAVAILABLE")
            self.assertFalse(path.exists())

    def test_initialized_database_is_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "platform.db"
            with patch.object(store, "PLATFORM_DB", path):
                store.init()
                self.assertEqual(store.database_status(), "AVAILABLE")

    def test_corrupt_database_is_unavailable_and_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "platform.db"
            raw = b"corrupt-private-database"
            path.write_bytes(raw)
            with patch.object(store, "PLATFORM_DB", path):
                self.assertEqual(store.database_status(), "UNAVAILABLE")
            self.assertEqual(path.read_bytes(), raw)

    def test_missing_required_table_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "platform.db"
            with closing(sqlite3.connect(path)) as connection:
                connection.execute("CREATE TABLE unrelated(id INTEGER)")
                connection.commit()
            with patch.object(store, "PLATFORM_DB", path):
                self.assertEqual(store.database_status(), "UNAVAILABLE")

    def test_invalid_json_column_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "platform.db"
            with patch.object(store, "PLATFORM_DB", path):
                store.init()
                with closing(sqlite3.connect(path)) as connection:
                    connection.execute(
                        "INSERT INTO de_task VALUES (?,?,?,?,?,?,?)",
                        (
                            "task-bad",
                            '{"payload":{"value":NaN}}',
                            "FAILED",
                            None,
                            "2026-11-29T00:00:00Z",
                            None,
                            None,
                        ),
                    )
                    connection.commit()
                self.assertEqual(store.database_status(), "UNAVAILABLE")

    def test_duplicate_key_in_service_json_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "platform.db"
            with patch.object(store, "PLATFORM_DB", path):
                store.init()
                with closing(sqlite3.connect(path)) as connection:
                    connection.execute(
                        "INSERT INTO de_service VALUES (?,?,?,?,?)",
                        (
                            "svc-bad",
                            "v1",
                            '{"kind":"first","kind":"second"}',
                            "REGISTERED",
                            "2026-11-29T00:00:00Z",
                        ),
                    )
                    connection.commit()
                self.assertEqual(store.database_status(), "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
