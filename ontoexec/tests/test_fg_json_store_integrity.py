"""Critical local JSON documents reject ambiguous or non-standard JSON."""
from __future__ import annotations

import ast
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import (
    adapters,
    contracts,
    d1,
    fg_abort_signal,
    fg_cancel,
    fg_cancel_intent,
    fg_context_receipt,
    fg_async_tasks,
    fg_idempotency,
    fg_in_flight,
    store,
    upstream,
)
from app.fg_json_store import dumps_json, read_json, write_json


class JSONStoreIntegrityTests(unittest.TestCase):
    def test_read_rejects_duplicate_keys_and_nonfinite_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "document.json"
            for raw, message in (
                (
                    '{"value":"first","value":"second"}',
                    "Duplicate key",
                ),
                (
                    '{"value":NaN}',
                    "non-finite",
                ),
            ):
                path.write_text(raw, encoding="utf-8")
                with self.subTest(raw=raw), self.assertRaisesRegex(
                    ValueError,
                    message,
                ):
                    read_json(path)

    def test_write_rejects_nonfinite_without_replacing_existing_document(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "document.json"
            write_json(path, {"value": 1})

            with self.assertRaisesRegex(ValueError, "non-finite"):
                write_json(path, {"value": float("inf")})

            self.assertEqual(read_json(path), {"value": 1})

    def test_write_retries_transient_windows_replace_denial(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "document.json"
            write_json(path, {"value": 1})
            real_replace = os.replace
            calls = 0

            def flaky_replace(source, target):
                nonlocal calls
                calls += 1
                if calls < 3:
                    raise PermissionError("temporary sharing violation")
                return real_replace(source, target)

            with patch(
                "app.fg_json_store.os.replace",
                side_effect=flaky_replace,
            ), patch("app.fg_json_store.time.sleep") as sleep:
                write_json(path, {"value": 2})

            self.assertEqual(calls, 3)
            self.assertEqual(sleep.call_count, 2)
            self.assertEqual(read_json(path), {"value": 2})

    def test_write_keeps_original_after_permanent_replace_denial(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "document.json"
            write_json(path, {"value": 1})
            original = path.read_bytes()

            with patch(
                "app.fg_json_store.os.replace",
                side_effect=PermissionError("persistent denial"),
            ), patch("app.fg_json_store.time.sleep"):
                with self.assertRaises(PermissionError):
                    write_json(path, {"value": 2})

            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(
                list(root.glob("document-*.tmp")),
                [],
            )

    def test_read_rejects_excessive_depth(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "deep.json"
            value = "leaf"
            for _ in range(65):
                value = {"value": value}
            path.write_text(
                __import__("json").dumps({"root": value}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "deeply nested"):
                read_json(path)

    def test_string_dump_rejects_nonfinite_values(self):
        with self.assertRaisesRegex(ValueError, "non-finite"):
            dumps_json({"value": float("nan")})

    def test_completion_cache_duplicate_key_is_unavailable(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            fg_idempotency,
            "DATA_DIR",
            Path(temporary),
        ):
            (Path(temporary) / fg_idempotency._STORE_NAME).write_text(
                '{"record":{"status":"first","status":"second"}}',
                encoding="utf-8",
            )

            self.assertEqual(
                fg_idempotency.completion_store_status(),
                "UNAVAILABLE",
            )

    def test_context_receipt_nonfinite_value_is_unavailable(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            fg_context_receipt.config,
            "DATA_DIR",
            Path(temporary),
        ):
            (Path(temporary) / fg_context_receipt._STORE).write_text(
                '{"receipt":{"expires":"2026-11-29T00:00:00+00:00",'
                '"unexpected":NaN}}',
                encoding="utf-8",
            )

            self.assertEqual(
                fg_context_receipt.receipt_store_status(),
                "UNAVAILABLE",
            )

    def test_cancel_abort_and_intent_stores_fail_closed_on_bad_json(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            cases = (
                (
                    fg_abort_signal,
                    fg_abort_signal._STORE,
                    '{"target":NaN}',
                    fg_abort_signal.abort_store_status,
                ),
                (
                    fg_cancel,
                    fg_cancel._STORE,
                    '{"request":{"body":{"status":"first",'
                    '"status":"second"}}}',
                    fg_cancel.cancel_store_status,
                ),
                (
                    fg_cancel_intent,
                    fg_cancel_intent._STORE,
                    '{"target":{"recorded":NaN}}',
                    fg_cancel_intent.intent_store_status,
                ),
            )
            for module, name, raw, probe in cases:
                (data_dir / name).write_text(raw, encoding="utf-8")
                target = module.config if hasattr(module, "config") else module
                with self.subTest(name=name), patch.object(
                    target,
                    "DATA_DIR",
                    data_dir,
                ):
                    self.assertEqual(probe(), "UNAVAILABLE")

    def test_async_task_and_in_flight_stores_fail_closed_on_bad_json(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary)
            (data_dir / fg_async_tasks._STORE).write_text(
                '{"task":{"state":"first","state":"second"}}',
                encoding="utf-8",
            )
            (data_dir / fg_in_flight._STORE).write_text(
                '{"target":{"state":NaN}}',
                encoding="utf-8",
            )
            with patch.object(
                fg_async_tasks.config,
                "DATA_DIR",
                data_dir,
            ), patch.dict(
                os.environ,
                {"DE_FG_ASYNC_TASKS": "1"},
            ), patch.object(
                fg_in_flight.config,
                "DATA_DIR",
                data_dir,
            ):
                self.assertEqual(
                    fg_async_tasks.async_task_store_status(),
                    "UNAVAILABLE",
                )
                self.assertEqual(
                    fg_in_flight.journal_store_status(),
                    "UNAVAILABLE",
                )

    def test_database_json_columns_fail_closed_on_ambiguous_values(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "platform.db"
            with patch.object(store, "PLATFORM_DB", database):
                store.init()
                connection = sqlite3.connect(database)
                try:
                    connection.execute(
                        "INSERT INTO de_service VALUES (?,?,?,?,?)",
                        (
                            "svc.bad",
                            "v1",
                            '{"kind":"first","kind":"second"}',
                            "REGISTERED",
                            "2026-11-29T00:00:00Z",
                        ),
                    )
                    connection.commit()
                finally:
                    connection.close()
                with self.assertRaisesRegex(ValueError, "Duplicate key"):
                    store.get_service("svc.bad", "v1")

                with self.assertRaisesRegex(ValueError, "non-finite"):
                    store.save_service(
                        {
                            "service_id": "svc.nonfinite",
                            "version": "v1",
                            "threshold": float("inf"),
                        },
                        "2026-11-29T00:00:00Z",
                    )
                self.assertIsNone(store.get_service("svc.nonfinite", "v1"))

    def test_file_assets_roles_and_contracts_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "assets.json").write_text(
                '{"asset":{"id":"first","id":"second"}}',
                encoding="utf-8",
            )
            (directory / "roles.json").write_text(
                '{"users":{"u1":{"roles":["planner"],"risk":NaN}}}',
                encoding="utf-8",
            )
            (directory / "duplicate.schema.json").write_text(
                '{"type":"object","type":"array"}',
                encoding="utf-8",
            )
            with patch.object(
                adapters,
                "DATA_DIR",
                directory,
            ), patch.object(
                d1,
                "DATA_DIR",
                directory,
            ), patch.object(
                contracts,
                "CONTRACTS_DIR",
                directory,
            ):
                contracts._load.cache_clear()
                with self.assertRaisesRegex(ValueError, "Duplicate key"):
                    d1._assets()
                with self.assertRaisesRegex(ValueError, "non-finite"):
                    adapters.MockAuthAdapter()._policy()
                with self.assertRaisesRegex(ValueError, "Duplicate key"):
                    contracts._load("duplicate.schema.json")
                contracts._load.cache_clear()

    def test_upstream_status_cache_is_strict_and_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "upstream_status.json"
            with patch.object(upstream, "CACHE", cache):
                upstream._write_status({"ok": True, "tables": 1})
                with self.assertRaisesRegex(ValueError, "non-finite"):
                    upstream._write_status({"ok": True, "elapsed": float("inf")})
                self.assertEqual(
                    read_json(cache),
                    {"ok": True, "tables": 1},
                )

    def test_app_json_loading_stays_centralized(self):
        app_dir = Path(__file__).resolve().parents[1] / "app"
        allowed = {"fg_events.py", "fg_json_store.py"}
        violations = []
        for path in app_dir.glob("*.py"):
            if path.name in allowed:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "json"
                    and func.attr in {"load", "loads", "dump"}
                ):
                    violations.append(
                        f"{path.relative_to(app_dir)}:{node.lineno}:{func.attr}"
                    )

        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
