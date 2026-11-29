"""Cross-platform exclusivity tests for local D/E runtime journals."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_async_recovery, fg_in_flight, fg_sync_runtime


class RuntimeLockTests(unittest.TestCase):
    def test_service_runtime_lock_is_exclusive_across_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            ready = Path(tmp) / "ready"
            code = (
                "import sys,time;"
                "from pathlib import Path;"
                "from app import config,fg_sync_runtime;"
                "config.DATA_DIR=Path(sys.argv[1]);"
                "ctx=fg_sync_runtime.service_runtime();"
                "ctx.__enter__();"
                "Path(sys.argv[2]).write_text('ready',encoding='utf-8');"
                "time.sleep(10)"
            )
            process = subprocess.Popen(
                [sys.executable, "-c", code, tmp, str(ready)],
                cwd=Path(__file__).resolve().parents[1],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not ready.exists():
                    if process.poll() is not None:
                        self.fail(f"lock holder exited early: {process.stderr.read()}")
                    time.sleep(0.02)
                self.assertTrue(ready.exists(), "lock holder did not start")
                with patch.object(config, "DATA_DIR", Path(tmp)), patch.object(
                    fg_in_flight, "reconcile_interrupted_services"
                ):
                    with self.assertRaisesRegex(RuntimeError, "single runtime"):
                        with fg_sync_runtime.service_runtime():
                            self.fail("second process acquired an owned runtime lock")
            finally:
                process.terminate()
                process.wait(timeout=5)
                process.stderr.close()
            with patch.object(config, "DATA_DIR", Path(tmp)), patch.object(
                fg_in_flight, "reconcile_interrupted_services"
            ):
                deadline = time.monotonic() + 5
                while True:
                    try:
                        with fg_sync_runtime.service_runtime():
                            pass
                        break
                    except RuntimeError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.05)

    def test_service_runtime_rejects_second_owner_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
        fg_in_flight, "reconcile_interrupted_services"
        ):
            with fg_sync_runtime.service_runtime():
                with self.assertRaisesRegex(RuntimeError, "single runtime"):
                    with fg_sync_runtime.service_runtime():
                        self.fail("second service runtime acquired the same data directory")
            with fg_sync_runtime.service_runtime():
                pass

    def test_async_runtime_rejects_second_owner_and_releases(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, {"DE_FG_ASYNC_TASKS": "1"}, clear=False
        ), patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_async_recovery, "reconcile_interrupted_tasks"
        ):
            with fg_async_recovery.async_runtime():
                with self.assertRaisesRegex(RuntimeError, "single runtime"):
                    with fg_async_recovery.async_runtime():
                        self.fail("second async runtime acquired the same data directory")
            with fg_async_recovery.async_runtime():
                pass

    def test_async_worker_duplicate_keeps_lock_until_closed(self):
        from app import fg_async_tasks

        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, {"DE_FG_ASYNC_TASKS": "1"}, clear=False
        ), patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_async_recovery, "reconcile_interrupted_tasks"
        ):
            with fg_async_recovery.async_runtime():
                lease = fg_async_recovery.acquire_worker_lease()
                self.assertIsNotNone(lease)
            try:
                with self.assertRaisesRegex(RuntimeError, "single runtime"):
                    with fg_async_recovery.async_runtime():
                        self.fail("worker lease did not retain the runtime lock")
            finally:
                os.close(lease)
            self.assertTrue(fg_async_tasks.wait_for_async_tasks(timeout=0))
            with fg_async_recovery.async_runtime():
                pass

    def test_sync_request_duplicate_keeps_lock_until_closed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_in_flight, "reconcile_interrupted_services"
        ):
            with fg_sync_runtime.service_runtime():
                lease = fg_sync_runtime.acquire_service_lease()
                self.assertIsNotNone(lease)
            try:
                with self.assertRaisesRegex(RuntimeError, "single runtime"):
                    with fg_sync_runtime.service_runtime():
                        self.fail("request lease did not retain the runtime lock")
            finally:
                os.close(lease)
            with fg_sync_runtime.service_runtime():
                pass


if __name__ == "__main__":
    unittest.main()
