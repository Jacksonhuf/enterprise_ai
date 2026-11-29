"""Completion cache reads must not race atomic replacement."""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_idempotency


class IdempotencyStoreLockTests(unittest.TestCase):
    def test_concurrent_reads_and_atomic_writes(self):
        errors = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ):
            def writer():
                try:
                    for value in range(100):
                        fg_idempotency.save_completed(
                            "owner",
                            "SERVICE_EXECUTION",
                            f"key-{value}",
                            "sha256:" + "0" * 64,
                            {"value": value},
                        )
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            def reader():
                try:
                    for value in range(100):
                        fg_idempotency.get_completed(
                            "owner",
                            "SERVICE_EXECUTION",
                            f"key-{value}",
                            "sha256:" + "0" * 64,
                        )
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(any(thread.is_alive() for thread in threads), errors)
            self.assertEqual(errors, [])
            self.assertTrue((Path(tmp) / "fg_idempotency.json").is_file())


if __name__ == "__main__":
    unittest.main()
