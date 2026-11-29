"""R21 health must not turn an unreadable event queue into a healthy zero."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import (
    config,
    fg_api,
    fg_async_tasks,
    fg_cancel,
    fg_context_receipt,
    fg_events,
    fg_idempotency,
    scenario,
    store,
    upstream,
)
from app.api import app as native_app


class HealthOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data = patch.object(config, "DATA_DIR", Path(self.temporary.name))
        self.data.start()
        self.completion_data = patch.object(
            fg_idempotency,
            "DATA_DIR",
            Path(self.temporary.name),
        )
        self.completion_data.start()
        self.cancel_data = patch.object(
            fg_cancel,
            "DATA_DIR",
            Path(self.temporary.name),
        )
        self.cancel_data.start()
        self.platform_db = Path(self.temporary.name) / "platform.db"
        self.store_data = patch.object(store, "PLATFORM_DB", self.platform_db)
        self.store_data.start()
        store.init()
        self.env = patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "private-service-token",
                "DE_FG_URL": "http://private-callback.example",
            },
            clear=False,
        )
        self.env.start()
        self.client = TestClient(fg_api.app)

    def tearDown(self):
        self.client.close()
        self.env.stop()
        self.store_data.stop()
        self.cancel_data.stop()
        self.completion_data.stop()
        self.data.stop()
        self.temporary.cleanup()

    def test_health_does_not_expose_callback_url(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private-callback", response.text)
        self.assertNotIn("private-service-token", response.text)
        self.assertNotIn("g1_url", response.json()["adapters"])
        self.assertTrue(response.json()["adapters"]["g1_url_configured"])

    def test_corrupt_outbox_is_unavailable_without_private_data(self):
        path = Path(self.temporary.name) / fg_events.OUTBOX_NAME
        raw = b'{"headers":{"Authorization":"private-token"}'
        path.write_bytes(raw)
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "DEGRADED", "outbox_delivery_status": "UNAVAILABLE"},
        )
        self.assertNotIn("outbox_pending", response.json())
        self.assertNotIn("private-", response.text)
        self.assertEqual(path.read_bytes(), raw)

    def test_corrupt_context_receipt_store_degrades_health(self):
        corrupt_shapes = (
            {"private": "receipt"},
            {
                "ctx_bad": {
                    "principal": [],
                    "versions": {"metric-1": "v1"},
                    "level": "EXECUTION_CONTEXT",
                    "expires": "2099-01-01T00:00:00+00:00",
                }
            },
            {
                "ctx_bad": {
                    "principal": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                    "versions": {},
                    "level": "EXECUTION_CONTEXT",
                    "expires": "2099-01-01T00:00:00+00:00",
                }
            },
            {
                "ctx_bad": {
                    "principal": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                    "versions": {"metric-1": "v1"},
                    "level": "private-level",
                    "expires": "2099-01-01T00:00:00+00:00",
                }
            },
        )
        for shape in corrupt_shapes:
            with self.subTest(shape=shape):
                fg_context_receipt._path().write_text(
                    json.dumps(shape),
                    encoding="utf-8",
                )
                response = self.client.get("/healthz")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(
                    response.json()["context_receipt_store_status"],
                    "UNAVAILABLE",
                )
                self.assertNotIn("private", response.text)

    def test_context_receipt_health_check_does_not_prune_file(self):
        fg_context_receipt._save(
            {
                "ctx_expired": {
                    "principal": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                    "versions": {"metric-1": "v1"},
                    "level": "EXECUTION_CONTEXT",
                    "expires": "2000-01-01T00:00:00+00:00",
                }
            }
        )
        raw = fg_context_receipt._path().read_bytes()
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["context_receipt_store_status"],
            "AVAILABLE",
        )
        self.assertEqual(fg_context_receipt._path().read_bytes(), raw)

    def test_queue_io_error_is_unavailable_without_path_disclosure(self):
        with patch.object(
            fg_events,
            "_load_outbox",
            side_effect=PermissionError("private-directory"),
        ):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["outbox_delivery_status"],
            "UNAVAILABLE",
        )
        self.assertNotIn("private-directory", response.text)

    def test_corrupt_async_task_store_is_unavailable(self):
        path = Path(self.temporary.name) / "fg_async_tasks.json"
        for raw in (
            b'{"task":{"owner":"private-token"}',
            b"[]",
            b"null",
            b'{"task":[]}',
        ):
            path.write_bytes(raw)
            with self.subTest(raw=raw), patch.dict(
                os.environ,
                {"DE_FG_ASYNC_TASKS": "1"},
                clear=False,
            ):
                response = self.client.get("/healthz")
            self.assertEqual(response.status_code, 503)
            payload = response.json()
            self.assertEqual(payload["status"], "DEGRADED")
            self.assertEqual(
                payload["async_task_store_status"], "UNAVAILABLE"
            )
            self.assertTrue(payload["async_tasks_enabled"])
            self.assertNotIn("private-", response.text)
            self.assertNotIn(self.temporary.name, response.text)
            self.assertEqual(path.read_bytes(), raw)

    def test_async_task_store_io_error_is_unavailable_without_path(self):
        with patch.dict(
            os.environ,
            {"DE_FG_ASYNC_TASKS": "1"},
            clear=False,
        ), patch.object(
            fg_async_tasks,
            "_load",
            side_effect=PermissionError("private-async-directory"),
        ):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["async_task_store_status"], "UNAVAILABLE"
        )
        self.assertNotIn("private-async-directory", response.text)

    def test_disabled_async_task_store_is_not_read(self):
        path = Path(self.temporary.name) / "fg_async_tasks.json"
        path.write_bytes(b"not-json")
        with patch.dict(
            os.environ,
            {"DE_FG_ASYNC_TASKS": "0"},
            clear=False,
        ):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "UP")
        self.assertEqual(
            response.json()["async_task_store_status"], "DISABLED"
        )

    def test_corrupt_sync_journal_is_unavailable(self):
        path = Path(self.temporary.name) / "fg_in_flight.json"
        for raw in (
            b'{"private-token":',
            b"[]",
            b'{"execution":[]}',
        ):
            path.write_bytes(raw)
            with self.subTest(raw=raw):
                response = self.client.get("/healthz")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["status"], "DEGRADED")
            self.assertEqual(
                response.json()["sync_journal_store_status"],
                "UNAVAILABLE",
            )
            self.assertNotIn("private-", response.text)
            self.assertEqual(path.read_bytes(), raw)

    def test_corrupt_completion_cache_is_unavailable(self):
        path = Path(self.temporary.name) / "fg_idempotency.json"
        for raw in (
            b'{"private-token":',
            b"[]",
            b'{"execution":[]}',
        ):
            path.write_bytes(raw)
            with self.subTest(raw=raw):
                response = self.client.get("/healthz")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["status"], "DEGRADED")
            self.assertEqual(
                response.json()["completion_cache_status"],
                "UNAVAILABLE",
            )
            self.assertNotIn("private-", response.text)
            self.assertEqual(path.read_bytes(), raw)

    def test_corrupt_pending_completion_events_are_unavailable(self):
        path = Path(self.temporary.name) / "fg_idempotency.json"
        path.write_text(
            json.dumps(
                {
                    "owner:SERVICE_EXECUTION:key": {
                        "operation": "SERVICE_EXECUTION",
                        "result": {"status": "SUCCESS"},
                        "pending_completion_events": [
                            {
                                "kind": "unknown",
                                "event": {"event_id": "private-event"},
                            }
                        ],
                    }
                }
            ),
            encoding="utf-8",
        )
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["completion_cache_status"],
            "UNAVAILABLE",
        )
        self.assertIsNone(
            response.json()["completion_event_recovery_pending"]
        )
        self.assertNotIn("private-event", response.text)

    def test_pending_completion_recovery_count_is_visible(self):
        fg_idempotency.save_completed(
            "42:app1:u1",
            "SERVICE_EXECUTION",
            "pending-count",
            "sha256:" + "a" * 64,
            {"status": "SUCCESS"},
            execution_id="exe_pending_count",
            service_execution_id="svc_pending_count",
            service_ref={"service_id": "svc-1", "version": "1"},
            dependency_snapshot_ref="snapshot_pending_count",
            principal={
                "tenant_id": "42",
                "actor_user_id": "u1",
                "application_id": "app1",
            },
            resource={
                "type": "SERVICE",
                "id": "svc-1",
                "actions": ["service.invoke"],
            },
            pending_completion_events=[
                {
                    "kind": "audit-events",
                    "event": {"event_id": "audit-svc_pending_count"},
                }
            ],
        )
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["completion_event_recovery_pending"],
            1,
        )

    def test_corrupt_cancellation_state_is_unavailable(self):
        stores = (
            (
                "fg_cancel_requests.json",
                "cancel_request_store_status",
                (b"[]", b'{"cancel":[]}'),
                False,
            ),
            (
                "fg_cancel_intents.json",
                "cancel_intent_store_status",
                (b"[]", b'{"execution":[]}'),
                False,
            ),
            (
                "fg_abort_signals.json",
                "abort_signal_store_status",
                (b"[]", b'{"execution":"yes"}'),
                True,
            ),
        )
        for filename, status_field, corrupt_shapes, abort_enabled in stores:
            path = Path(self.temporary.name) / filename
            with patch.dict(
                os.environ,
                {"DE_FG_ASYNC_ABORT": "1" if abort_enabled else "0"},
            ):
                for raw in corrupt_shapes:
                    path.write_bytes(raw)
                    with self.subTest(
                        filename=filename,
                        raw=raw,
                    ):
                        response = self.client.get("/healthz")
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.json()["status"], "DEGRADED")
                    self.assertEqual(
                        response.json()[status_field],
                        "UNAVAILABLE",
                    )
                    self.assertNotIn("private-", response.text)
                    self.assertEqual(path.read_bytes(), raw)

    def test_disabled_cooperative_abort_store_is_not_probed(self):
        path = Path(self.temporary.name) / "fg_abort_signals.json"
        raw = b'{"private":"invalid-abort-store"}'
        path.write_bytes(raw)
        with patch.dict(os.environ, {"DE_FG_ASYNC_ABORT": "0"}):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["abort_signal_store_status"],
            "DISABLED",
        )
        self.assertEqual(path.read_bytes(), raw)
        self.assertNotIn("private", response.text)

    def test_platform_database_missing_or_corrupt_is_unavailable(self):
        self.platform_db.unlink()
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "DEGRADED")
        self.assertEqual(
            response.json()["platform_database_status"], "UNAVAILABLE"
        )
        self.assertFalse(self.platform_db.exists())

        raw = b"not-a-sqlite-database"
        self.platform_db.write_bytes(raw)
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["platform_database_status"], "UNAVAILABLE"
        )
        self.assertNotIn(self.temporary.name, response.text)
        self.assertEqual(self.platform_db.read_bytes(), raw)

    def test_corrupt_platform_json_is_redacted_by_health(self):
        with closing(sqlite3.connect(self.platform_db)) as connection:
            connection.execute(
                "INSERT INTO de_task VALUES (?,?,?,?,?,?,?)",
                (
                    "private-task-id",
                    '{"payload":{"value":NaN}}',
                    "FAILED",
                    None,
                    "2026-11-29T00:00:00Z",
                    None,
                    None,
                ),
            )
            connection.commit()

        response = self.client.get("/healthz")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["platform_database_status"],
            "UNAVAILABLE",
        )
        self.assertNotIn("private-task-id", response.text)
        self.assertNotIn("NaN", response.text)
        self.assertNotIn("de_task", response.text)
        self.assertNotIn(self.temporary.name, response.text)

    def test_integrated_mode_reports_business_database_health(self):
        scenario_db = Path(self.temporary.name) / "scenario.db"
        upstream_db = Path(self.temporary.name) / "upstream.db"
        with closing(sqlite3.connect(scenario_db)) as connection:
            for table, columns in scenario.CSV_TABLES.items():
                connection.execute(
                    f'CREATE TABLE "{table}"('
                    + ",".join(f'"{column}" TEXT' for column in columns)
                    + ")"
                )
            connection.commit()
        with patch.object(scenario, "CSV_DB", scenario_db), patch.object(
            upstream,
            "UPSTREAM_DB",
            upstream_db,
        ), patch.dict(
            os.environ,
            {"DE_FG_DOWNSTREAM": "integrated"},
            clear=False,
        ):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json()["scenario_database_status"], "AVAILABLE"
        )

        scenario_db.write_bytes(b"corrupt-business-database")
        with patch.object(scenario, "CSV_DB", scenario_db), patch.object(
            upstream,
            "UPSTREAM_DB",
            upstream_db,
        ), patch.dict(
            os.environ,
            {"DE_FG_DOWNSTREAM": "integrated"},
            clear=False,
        ):
            response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["scenario_database_status"], "UNAVAILABLE"
        )

    def test_native_health_does_not_expose_adapter_urls(self):
        with patch.dict(
            os.environ,
            {
                "DE_C2_URL": "http://private-c2.example",
                "DE_G1_URL": "http://private-g1.example",
            },
            clear=False,
        ):
            response = TestClient(native_app).get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("private-c2", response.text)
        self.assertNotIn("private-g1", response.text)
        adapters = response.json()["adapters"]
        self.assertNotIn("c2_url", adapters)
        self.assertNotIn("g1_url", adapters)
        self.assertTrue(adapters["c2_url_configured"])
        self.assertTrue(adapters["g1_url_configured"])


if __name__ == "__main__":
    unittest.main()
