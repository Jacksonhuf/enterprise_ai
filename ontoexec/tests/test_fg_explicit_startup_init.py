"""Startup never creates schema unless explicit local bootstrap is enabled."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import api, config, fg_api, store


class ExplicitStartupInitializationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary.name)
        self.platform_db = self.data_dir / "platform.db"

    def tearDown(self):
        self.temporary.cleanup()

    def patches(self, **env):
        values = {
            "COGNARA_SERVICE_TOKEN": "explicit-init-token",
            "DE_FG_URL": "http://explicit-init.invalid",
            "DE_FG_DOWNSTREAM": "rules",
            "DE_FG_ASYNC_TASKS": "0",
            "DE_FG_EVENT_OUTBOX_INTERVAL_SEC": "0",
            **env,
        }
        return (
            patch.object(config, "DATA_DIR", self.data_dir),
            patch.object(config, "PLATFORM_DB", self.platform_db),
            patch.object(store, "PLATFORM_DB", self.platform_db),
            patch.object(fg_api, "DATA_DIR", self.data_dir),
            patch.dict(os.environ, values, clear=False),
        )

    async def enter_lifespan(self):
        async with fg_api.lifespan(fg_api.app):
            pass

    def test_missing_schema_is_not_created_by_default_startup(self):
        contexts = self.patches(DE_STARTUP_BOOTSTRAP="0")
        with contexts[0], contexts[1], contexts[2], contexts[3], contexts[4]:
            with self.assertRaisesRegex(RuntimeError, "not initialized"):
                asyncio.run(self.enter_lifespan())
            self.assertFalse(self.platform_db.exists())

    def test_explicit_bootstrap_flag_initializes_local_schema(self):
        contexts = self.patches(DE_STARTUP_BOOTSTRAP="1")
        with contexts[0], contexts[1], contexts[2], contexts[3], contexts[4]:
            asyncio.run(self.enter_lifespan())
            self.assertTrue(self.platform_db.is_file())
            self.assertEqual(store.database_status(), "AVAILABLE")

    def test_native_api_default_startup_does_not_create_schema(self):
        contexts = self.patches(DE_STARTUP_BOOTSTRAP="0")
        with contexts[0], contexts[1], contexts[2], contexts[3], contexts[4]:
            with self.assertRaisesRegex(RuntimeError, "not initialized"):
                api._startup()
            self.assertFalse(self.platform_db.exists())

    def test_default_startup_with_existing_schema_is_non_mutating(self):
        contexts = self.patches(DE_STARTUP_BOOTSTRAP="0")
        with contexts[0], contexts[1], contexts[2], contexts[3], contexts[4]:
            store.init()
            store.save_execution(
                {
                    "execution_id": "exe_existing_schema",
                    "task_id": "task_existing_schema",
                    "capability_type": "BASIC_RULE",
                    "capability_version": "1.0.0",
                    "status": "SUCCESS",
                    "duration_ms": 1,
                    "created_at": "2026-11-29T00:00:00+00:00",
                }
            )
            before = self.platform_db.read_bytes()
            asyncio.run(self.enter_lifespan())
            self.assertEqual(self.platform_db.read_bytes(), before)
            self.assertFalse((self.data_dir / "assets.json").exists())
            self.assertEqual(store.database_status(), "AVAILABLE")

    def test_explicit_init_command_creates_schema(self):
        env = {
            **os.environ,
            "DE_DATA_DIR": str(self.data_dir),
            "DE_FG_DOWNSTREAM": "rules",
        }
        process = subprocess.run(
            [sys.executable, "-m", "app.init_db"],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )

        self.assertEqual(process.returncode, 0, process.stderr)
        output = json.loads(process.stdout)
        self.assertEqual(output["status"], "INITIALIZED")
        self.assertEqual(output["platform_database_status"], "AVAILABLE")
        self.assertTrue(self.platform_db.is_file())


if __name__ == "__main__":
    unittest.main()
