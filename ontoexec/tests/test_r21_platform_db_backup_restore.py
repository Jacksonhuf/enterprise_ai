"""Local SQLite platform-store backup/restore rehearsal for R21."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import (
    config,
    fg_abort_signal,
    fg_cancel,
    fg_cancel_intent,
    fg_context_receipt,
    fg_events,
    fg_idempotency,
    fg_in_flight,
    scenario,
    store,
    upstream,
)


def backup_database(source_path: Path, target_path: Path) -> None:
    source = sqlite3.connect(source_path)
    target = sqlite3.connect(target_path)
    try:
        source.backup(target)
        target.commit()
    finally:
        target.close()
        source.close()


def integrity_check(path: Path) -> str:
    connection = sqlite3.connect(path)
    try:
        return connection.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        connection.close()


def restore_local_json_snapshot(
    snapshot: Path,
    target: Path,
    manifest: dict[str, str],
) -> None:
    for name, digest in manifest.items():
        source = snapshot / name
        actual = hashlib.sha256(source.read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"snapshot digest mismatch: {name}")
    target.mkdir(parents=True, exist_ok=True)
    for name in manifest:
        shutil.copy2(snapshot / name, target / name)


class PlatformDatabaseBackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "platform.db"
        self.config_data = patch.object(config, "DATA_DIR", self.root)
        self.config_data.start()
        self.idempotency_data = patch.object(
            fg_idempotency,
            "DATA_DIR",
            self.root,
        )
        self.idempotency_data.start()
        self.database = patch.object(store, "PLATFORM_DB", self.source)
        self.database.start()
        store.init()

    def tearDown(self):
        self.database.stop()
        self.idempotency_data.stop()
        self.config_data.stop()
        self.temporary.cleanup()

    def seed(self):
        store.save_execution(
            {
                "execution_id": "exe_backup_1",
                "task_id": "task_backup_1",
                "capability_type": "BASIC_RULE",
                "capability_version": "1.0.0",
                "status": "SUCCESS",
                "duration_ms": 1,
                "created_at": "2026-11-29T00:00:00+00:00",
            }
        )
        store.save_task(
            "task_backup_1",
            {"request_id": "request_backup_1"},
            "SUCCESS",
            "exe_backup_1",
            "2026-11-29T00:00:00+00:00",
            None,
            {"value": 7},
        )
        store.save_evidence(
            "evd_backup_1",
            "exe_backup_1",
            {"result_digest": "sha256:fixture"},
            "2026-11-29T00:00:00+00:00",
        )

    def test_consistent_backup_restores_committed_platform_records(self):
        self.seed()
        backup = self.root / "platform-backup.db"
        restore = self.root / "platform-restore.db"
        backup_database(self.source, backup)
        digest = hashlib.sha256(backup.read_bytes()).hexdigest()

        self.assertEqual(integrity_check(backup), "ok")
        self.assertEqual(len(digest), 64)

        with closing(sqlite3.connect(self.source)) as connection, connection:
            connection.execute(
                "UPDATE de_task SET status=? WHERE task_id=?",
                ("FAILED", "task_backup_1"),
            )
            connection.execute(
                "DELETE FROM de_evidence WHERE evidence_id=?",
                ("evd_backup_1",),
            )
        self.assertEqual(store.get_task("task_backup_1")["status"], "FAILED")
        self.assertIsNone(store.get_evidence("evd_backup_1"))

        backup_database(backup, restore)
        self.assertEqual(integrity_check(restore), "ok")
        with patch.object(store, "PLATFORM_DB", restore):
            self.assertEqual(store.database_status(), "AVAILABLE")
            self.assertEqual(store.get_task("task_backup_1")["status"], "SUCCESS")
            self.assertEqual(
                store.get_evidence("evd_backup_1")["result_digest"],
                "sha256:fixture",
            )

    def test_corrupt_backup_is_detected_before_restore(self):
        self.seed()
        backup = self.root / "corrupt-backup.db"
        backup.write_bytes(b"not-a-sqlite-database")

        with self.assertRaises(sqlite3.DatabaseError):
            self.assertEqual(integrity_check(backup), "ok")
        self.assertTrue(backup.exists())
        self.assertEqual(store.get_task("task_backup_1")["status"], "SUCCESS")

    def test_platform_and_business_databases_restore_together(self):
        self.seed()
        business = self.root / "upstream.db"
        with closing(sqlite3.connect(business)) as connection, connection:
            connection.execute(
                "CREATE TABLE customer_orders("
                "order_id TEXT PRIMARY KEY, item_id TEXT, quantity INTEGER)"
            )
            connection.execute(
                "INSERT INTO customer_orders VALUES (?,?,?)",
                ("SO1003", "FG_B200", 120),
            )

        platform_backup = self.root / "platform-backup.db"
        business_backup = self.root / "business-backup.db"
        platform_restore = self.root / "platform-restore.db"
        business_restore = self.root / "business-restore.db"
        backup_database(self.source, platform_backup)
        backup_database(business, business_backup)
        self.assertEqual(integrity_check(platform_backup), "ok")
        self.assertEqual(integrity_check(business_backup), "ok")

        with closing(sqlite3.connect(self.source)) as connection, connection:
            connection.execute(
                "DELETE FROM de_task WHERE task_id=?",
                ("task_backup_1",),
            )
        with closing(sqlite3.connect(business)) as connection, connection:
            connection.execute(
                "DELETE FROM customer_orders WHERE order_id=?",
                ("SO1003",),
            )

        backup_database(platform_backup, platform_restore)
        backup_database(business_backup, business_restore)
        with patch.object(store, "PLATFORM_DB", platform_restore), patch.object(
            upstream,
            "UPSTREAM_DB",
            business_restore,
        ):
            self.assertEqual(store.get_task("task_backup_1")["status"], "SUCCESS")
            self.assertTrue(scenario.use_upstream())
            with closing(scenario.connect()) as connection:
                order = connection.execute(
                    "SELECT order_id FROM customer_orders WHERE order_id=?",
                    ("SO1003",),
                ).fetchone()
            self.assertEqual(order["order_id"], "SO1003")

    def test_critical_local_json_state_restores_together(self):
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        fg_idempotency.save_completed(
            "42:app1:u1",
            "SERVICE_EXECUTION",
            "snapshot-key",
            "sha256:" + "a" * 64,
            {"status": "SUCCESS"},
            execution_id="exe_snapshot_1",
            service_execution_id="svc_snapshot_1",
            service_ref={"service_id": "svc-1", "version": "1"},
            dependency_snapshot_ref="snapshot_ref_1",
            principal=principal,
            resource={
                "type": "SERVICE",
                "id": "svc-1",
                "actions": ["service.invoke"],
            },
        )
        receipt = fg_context_receipt.issue_context_receipt(
            principal,
            {"metric-1": "v1"},
            "EXECUTION_CONTEXT",
        )
        fg_events.enqueue_outbox(
            "usage-events",
            {},
            {"event_id": "snapshot-event-1"},
        )
        cancel_key = fg_cancel.cancel_replay_key(
            principal,
            "DIRECT_EXECUTION",
            "snapshot-cancel-key",
        )
        fg_cancel.record(
            cancel_key,
            {
                "cancel_request_id": "cancel_snapshot_1",
                "target_id": "exe_snapshot_1",
                "status": "ACCEPTED",
            },
        )
        fg_cancel_intent.record_intent("exe_snapshot_1")
        fg_abort_signal.request_abort("svc_snapshot_1")
        fg_in_flight._save({
            "svc_snapshot_1": {
                "kind": "SERVICE_EXECUTION",
                "operation": "SERVICE_EXECUTION",
                "state": "INTERRUPTED",
            },
            "exe_snapshot_1": {
                "kind": "EXECUTION",
                "operation": "SERVICE_EXECUTION",
                "service_execution_id": "svc_snapshot_1",
                "state": "UNCERTAIN",
            },
        })
        files = (
            fg_idempotency._path(),
            fg_context_receipt._path(),
            fg_events._outbox_path(),
            fg_cancel._path(),
            fg_cancel_intent._path(),
            fg_abort_signal._path(),
            fg_in_flight._path(),
        )
        snapshot = self.root / "local-json-snapshot"
        snapshot.mkdir()
        manifest = {}
        for source in files:
            target = snapshot / source.name
            shutil.copy2(source, target)
            manifest[source.name] = hashlib.sha256(
                target.read_bytes()
            ).hexdigest()
        (snapshot / "manifest.json").write_text(
            json.dumps(manifest, sort_keys=True),
            encoding="utf-8",
        )
        for source in files:
            source.unlink()

        restore_local_json_snapshot(snapshot, self.root, manifest)

        self.assertEqual(
            fg_idempotency.get_completed(
                "42:app1:u1",
                "SERVICE_EXECUTION",
                "snapshot-key",
                "sha256:" + "a" * 64,
            )["execution_id"],
            "exe_snapshot_1",
        )
        self.assertIn(receipt, fg_context_receipt._load())
        self.assertEqual(
            fg_events._load_outbox()[0]["event"]["event_id"],
            "snapshot-event-1",
        )
        self.assertEqual(
            fg_cancel.replay(cancel_key)["cancel_request_id"],
            "cancel_snapshot_1",
        )
        self.assertTrue(fg_cancel_intent.has_intent("exe_snapshot_1"))
        self.assertTrue(fg_abort_signal.abort_requested("svc_snapshot_1"))
        self.assertEqual(
            fg_in_flight.record_by_id("svc_snapshot_1")["state"],
            "INTERRUPTED",
        )
        self.assertEqual(
            fg_in_flight.record_by_id("exe_snapshot_1")["state"],
            "UNCERTAIN",
        )

    def test_corrupt_json_snapshot_is_rejected_before_restore(self):
        snapshot = self.root / "corrupt-json-snapshot"
        snapshot.mkdir()
        target = self.root / "json-target"
        target.mkdir()
        expected = b'{"state":"original"}'
        (target / "state.json").write_bytes(expected)
        (snapshot / "state.json").write_bytes(b'{"state":"tampered"}')
        manifest = {
            "state.json": hashlib.sha256(
                b'{"state":"snapshot"}'
            ).hexdigest(),
        }

        with self.assertRaises(ValueError):
            restore_local_json_snapshot(snapshot, target, manifest)
        self.assertEqual((target / "state.json").read_bytes(), expected)


if __name__ == "__main__":
    unittest.main()
