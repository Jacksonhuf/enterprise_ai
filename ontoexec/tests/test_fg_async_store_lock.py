"""Concurrent async task reads must not block Windows atomic replacement."""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_async_tasks


class AsyncStoreLockTests(unittest.TestCase):
    def test_concurrent_reads_and_atomic_writes(self):
        errors = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ):
            def writer():
                try:
                    for value in range(100):
                        with fg_async_tasks._lock:
                            fg_async_tasks._save({"row": {"value": value}})
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            def reader():
                try:
                    for _ in range(100):
                        task = fg_async_tasks.get_task("row")
                        if task is not None and not isinstance(task.get("value"), int):
                            raise AssertionError("invalid task snapshot")
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(any(thread.is_alive() for thread in threads), errors)
            self.assertEqual(errors, [])
            self.assertTrue((Path(tmp) / "fg_async_tasks.json").is_file())


if __name__ == "__main__":
    unittest.main()
