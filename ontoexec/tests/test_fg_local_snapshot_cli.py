"""R21 local critical-state snapshot CLI verification."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ontoexec/scripts/fg_local_snapshot.py"
sys.path.insert(0, str(ROOT / "ontoexec" / "scripts"))

from fg_local_snapshot import (  # noqa: E402
    CRITICAL_FILES,
    create_snapshot,
    restore_snapshot,
    verify_snapshot,
)
import fg_local_snapshot as snapshot_cli  # noqa: E402


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )


class LocalSnapshotCliTests(unittest.TestCase):
    def test_create_and_restore_verified_critical_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            first = data / CRITICAL_FILES[0]
            outbox = data / CRITICAL_FILES[2]
            first.write_text('{"completed":true}\n', encoding="utf-8")
            outbox.write_text('{"event_id":"event-1"}\n', encoding="utf-8")
            snapshot = root / "snapshot"

            manifest = create_snapshot(data, snapshot)

            self.assertEqual(set(manifest["files"]), {first.name, outbox.name})
            self.assertEqual(
                set(manifest["missing_files"]),
                set(CRITICAL_FILES) - {first.name, outbox.name},
            )
            self.assertEqual(
                set(verify_snapshot(snapshot)["files"]),
                {first.name, outbox.name},
            )
            first.write_text('{"completed":false}\n', encoding="utf-8")
            outbox.unlink()

            with self.assertRaises(ValueError):
                restore_snapshot(snapshot, data, confirm=False)
            self.assertFalse(json.loads(first.read_text(encoding="utf-8"))["completed"])
            self.assertFalse(outbox.exists())

            result = restore_snapshot(snapshot, data, confirm=True)
            self.assertEqual(
                set(result["restored_files"]),
                {first.name, outbox.name},
            )
            self.assertTrue(json.loads(first.read_text(encoding="utf-8"))["completed"])
            self.assertIn("event-1", outbox.read_text(encoding="utf-8"))

    def test_corrupt_snapshot_is_rejected_before_target_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            target = data / CRITICAL_FILES[0]
            original = b'{"state":"original"}\n'
            target.write_bytes(original)
            snapshot = root / "snapshot"
            create_snapshot(data, snapshot)
            (snapshot / target.name).write_bytes(b'{"state":"tampered"}\n')

            verified = run_cli("verify", "--snapshot", str(snapshot))
            self.assertEqual(verified.returncode, 1)
            self.assertEqual(verified.stdout, "")

            with self.assertRaises(ValueError):
                restore_snapshot(snapshot, data, confirm=True)

            self.assertEqual(target.read_bytes(), original)

    def test_existing_output_and_invalid_targets_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            output = root / "snapshot"
            output.mkdir()
            (output / "private.txt").write_text("keep", encoding="utf-8")

            with self.assertRaises(ValueError):
                create_snapshot(data, output)
            self.assertEqual((output / "private.txt").read_text(encoding="utf-8"), "keep")

            with self.assertRaises(ValueError):
                restore_snapshot(output, root / "missing", confirm=True)

    def test_platform_database_uses_consistent_backup_and_explicit_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            critical = data / CRITICAL_FILES[0]
            critical.write_text('{"completed":true}\n', encoding="utf-8")
            platform = root / "platform.db"
            with closing(sqlite3.connect(platform)) as connection, connection:
                connection.execute("CREATE TABLE marker(value TEXT)")
                connection.execute("INSERT INTO marker VALUES ('preserved')")
            business = root / "business.db"
            with closing(sqlite3.connect(business)) as connection, connection:
                connection.execute("CREATE TABLE orders(order_id TEXT)")
                connection.execute("INSERT INTO orders VALUES ('SO1003')")
            snapshot = root / "snapshot"

            manifest = create_snapshot(
                data,
                snapshot,
                platform_db=platform,
                business_db=business,
            )
            self.assertEqual(
                manifest["platform_database"]["integrity"],
                "ok",
            )
            self.assertEqual(
                manifest["business_database"]["integrity"],
                "ok",
            )
            verified = run_cli("verify", "--snapshot", str(snapshot))
            self.assertEqual(verified.returncode, 0, verified.stderr)
            verified_body = json.loads(verified.stdout)
            self.assertTrue(verified_body["snapshot_valid"])
            self.assertEqual(verified_body["sqlite_database_count"], 2)
            self.assertEqual(verified_body["missing_count"], 7)
            with closing(sqlite3.connect(platform)) as connection, connection:
                connection.execute("UPDATE marker SET value='changed'")
            with closing(sqlite3.connect(business)) as connection, connection:
                connection.execute("UPDATE orders SET order_id='changed'")
            critical.write_text('{"completed":false}\n', encoding="utf-8")

            with self.assertRaises(ValueError):
                restore_snapshot(snapshot, data, confirm=True)
            self.assertFalse(
                json.loads(critical.read_text(encoding="utf-8"))["completed"]
            )

            restored_database = root / "restored-platform.db"
            restored_business = root / "restored-business.db"
            result = restore_snapshot(
                snapshot,
                data,
                confirm=True,
                target_platform_db=restored_database,
                target_business_db=restored_business,
            )

            self.assertTrue(
                json.loads(critical.read_text(encoding="utf-8"))["completed"]
            )
            self.assertEqual(result["restored_platform_database"], restored_database.name)
            self.assertEqual(
                result["restored_business_database"],
                restored_business.name,
            )
            with closing(sqlite3.connect(restored_database)) as connection:
                self.assertEqual(
                    connection.execute("SELECT value FROM marker").fetchone()[0],
                    "preserved",
                )
            with closing(sqlite3.connect(restored_business)) as connection:
                self.assertEqual(
                    connection.execute("SELECT order_id FROM orders").fetchone()[0],
                    "SO1003",
                )

    def test_cli_errors_do_not_echo_private_paths_or_content(self):
        with tempfile.TemporaryDirectory(prefix="private-snapshot-") as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            snapshot = root / "snapshot"
            snapshot.mkdir()
            (snapshot / "manifest.json").write_text(
                '{"private":"private-token"}',
                encoding="utf-8",
            )

            result = run_cli(
                "restore",
                "--snapshot",
                str(snapshot),
                "--data-dir",
                str(data),
                "--confirm",
            )

            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertNotIn(str(root), result.stderr)
            self.assertNotIn("private-token", result.stderr)
            self.assertEqual(
                result.stderr,
                "Local snapshot operation failed; no unverified file was restored.\n",
            )

    def test_restore_rolls_back_all_targets_after_midway_replace_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            first = data / CRITICAL_FILES[0]
            second = data / CRITICAL_FILES[1]
            first.write_text('{"value":"snapshot-a"}\n', encoding="utf-8")
            second.write_text('{"value":"snapshot-b"}\n', encoding="utf-8")
            platform = root / "platform.db"
            with closing(sqlite3.connect(platform)) as connection, connection:
                connection.execute("CREATE TABLE marker(value TEXT)")
                connection.execute("INSERT INTO marker VALUES ('snapshot')")
            snapshot = root / "snapshot"
            create_snapshot(data, snapshot, platform_db=platform)

            first.write_text('{"value":"current-a"}\n', encoding="utf-8")
            second.write_text('{"value":"current-b"}\n', encoding="utf-8")
            with closing(sqlite3.connect(platform)) as connection, connection:
                connection.execute("UPDATE marker SET value='current'")

            real_replace = snapshot_cli.os.replace
            calls = 0

            def fail_second_replace(source, target):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise OSError("simulated replace failure")
                return real_replace(source, target)

            with patch.object(
                snapshot_cli.os,
                "replace",
                side_effect=fail_second_replace,
            ):
                with self.assertRaises(OSError):
                    restore_snapshot(
                        snapshot,
                        data,
                        confirm=True,
                        target_platform_db=platform,
                    )

            self.assertIn("current-a", first.read_text(encoding="utf-8"))
            self.assertIn("current-b", second.read_text(encoding="utf-8"))
            with closing(sqlite3.connect(platform)) as connection:
                self.assertEqual(
                    connection.execute("SELECT value FROM marker").fetchone()[0],
                    "current",
                )


if __name__ == "__main__":
    unittest.main()
