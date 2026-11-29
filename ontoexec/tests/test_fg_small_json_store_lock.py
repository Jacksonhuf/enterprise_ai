"""Cancel/abort JSON state must remain readable during atomic updates."""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import (
    config,
    fg_abort_signal,
    fg_cancel,
    fg_cancel_intent,
    fg_context_receipt,
)


class SmallJSONStoreLockTests(unittest.TestCase):
    def test_abort_signal_concurrent_read_write(self):
        errors = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(config, "DATA_DIR", Path(tmp)):
            def writer():
                try:
                    for _ in range(100):
                        fg_abort_signal.request_abort("target")
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            def reader():
                try:
                    for _ in range(100):
                        fg_abort_signal.abort_requested("target")
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertEqual(errors, [])
            self.assertTrue(fg_abort_signal.abort_requested("target"))

    def test_cancel_record_concurrent_read_write(self):
        errors = []
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(fg_cancel, "DATA_DIR", Path(tmp)):
                def writer():
                    try:
                        for _ in range(100):
                            fg_cancel.record("key", {"status": "CANCEL_RECEIVED"})
                    except Exception as exc:  # pragma: no cover - surfaced below
                        errors.append(exc)

                def reader():
                    try:
                        for _ in range(100):
                            fg_cancel.replay("key")
                    except Exception as exc:  # pragma: no cover - surfaced below
                        errors.append(exc)

                threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=10)
                self.assertEqual(errors, [])
                self.assertEqual(fg_cancel.replay("key"), {"status": "CANCEL_RECEIVED"})

    def test_cancel_intent_concurrent_read_write(self):
        errors = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(config, "DATA_DIR", Path(tmp)):
            def writer():
                try:
                    for _ in range(100):
                        fg_cancel_intent.record_intent("target")
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            def reader():
                try:
                    for _ in range(100):
                        fg_cancel_intent.has_intent("target")
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertEqual(errors, [])
            self.assertTrue(fg_cancel_intent.has_intent("target"))

    def test_context_receipt_concurrent_issue_and_health(self):
        errors = []
        principal = {
            "tenant_id": "42",
            "actor_user_id": "u1",
            "application_id": "app1",
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config,
            "DATA_DIR",
            Path(tmp),
        ):
            def writer():
                try:
                    for index in range(100):
                        fg_context_receipt.issue_context_receipt(
                            principal,
                            {f"metric-{index}": "v1"},
                            "EXECUTION_CONTEXT",
                        )
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            def reader():
                try:
                    for _ in range(100):
                        fg_context_receipt.receipt_store_status()
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [
                threading.Thread(target=writer),
                threading.Thread(target=reader),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertEqual(errors, [])
            self.assertEqual(
                len(fg_context_receipt._load()),
                100,
            )


if __name__ == "__main__":
    unittest.main()
