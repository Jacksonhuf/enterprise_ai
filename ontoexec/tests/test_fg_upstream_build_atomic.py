"""Upstream database rebuilds replace the prior usable database atomically."""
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


class UpstreamBuildAtomicTests(unittest.TestCase):
    def _old_database(self, path: Path) -> None:
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TABLE old_marker(value TEXT)")
            connection.execute(
                "INSERT INTO old_marker VALUES ('preserved')"
            )
            connection.commit()

    def test_failed_forced_rebuild_preserves_old_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            (source / "create-database.sql").write_text(
                "CREATE TABLE duplicate_table (\n"
                "  id INT\n"
                ");\n"
                "CREATE TABLE duplicate_table (\n"
                "  id INT\n"
                ");\n",
                encoding="utf-8",
            )
            database = root / "upstream.db"
            self._old_database(database)
            with patch.object(upstream, "_unpacked", return_value=source), patch.object(
                upstream,
                "UPSTREAM_DB",
                database,
            ), patch.object(
                upstream,
                "DATA_DIR",
                root,
            ), patch.object(
                upstream,
                "CACHE",
                root / "status.json",
            ):
                with self.assertRaises(sqlite3.OperationalError):
                    upstream.build_db(force=True)

            with closing(sqlite3.connect(database)) as connection:
                value = connection.execute(
                    "SELECT value FROM old_marker"
                ).fetchone()[0]
            self.assertEqual(value, "preserved")
            self.assertEqual(list(root.glob("upstream-*.tmp.db")), [])

    def test_successful_rebuild_atomically_replaces_old_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            (source / "create-database.sql").write_text(
                "CREATE TABLE new_table (\n"
                "  id INT\n"
                ");\n"
                "INSERT INTO new_table VALUES (7);\n",
                encoding="utf-8",
            )
            database = root / "upstream.db"
            self._old_database(database)
            with patch.object(upstream, "_unpacked", return_value=source), patch.object(
                upstream,
                "UPSTREAM_DB",
                database,
            ), patch.object(
                upstream,
                "DATA_DIR",
                root,
            ), patch.object(
                upstream,
                "CACHE",
                root / "status.json",
            ):
                result = upstream.build_db(force=True)

            self.assertTrue(result["ok"])
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT id FROM new_table"
                    ).fetchone()[0],
                    7,
                )
                old = connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='old_marker'"
                ).fetchone()
            self.assertIsNone(old)

    def test_status_cache_failure_does_not_negate_committed_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            (source / "create-database.sql").write_text(
                "CREATE TABLE committed_table (\n"
                "  id INT\n"
                ");\n",
                encoding="utf-8",
            )
            database = root / "upstream.db"
            with patch.object(upstream, "_unpacked", return_value=source), patch.object(
                upstream,
                "UPSTREAM_DB",
                database,
            ), patch.object(
                upstream,
                "DATA_DIR",
                root,
            ), patch.object(
                upstream,
                "_write_status",
                side_effect=OSError("status cache unavailable"),
            ):
                with self.assertLogs("app.upstream", level="WARNING"):
                    result = upstream.build_db(force=True)

            self.assertTrue(result["ok"])
            self.assertEqual(result["status_cache"], "UNAVAILABLE")
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(
                    connection.execute(
                        "SELECT name FROM sqlite_master "
                        "WHERE type='table' AND name='committed_table'"
                    ).fetchone()[0],
                    "committed_table",
                )


if __name__ == "__main__":
    unittest.main()
