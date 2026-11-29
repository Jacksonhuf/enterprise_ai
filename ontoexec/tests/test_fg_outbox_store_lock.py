"""R13 outbox reads and atomic writes are safe under concurrent access."""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_events


class OutboxStoreLockTests(unittest.TestCase):
    def test_parallel_enqueue_and_snapshot(self):
        errors = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ):
            def writer(start):
                try:
                    for value in range(start, start + 20):
                        fg_events.enqueue_outbox(
                            "usage-events",
                            {},
                            {"event_id": f"usage-{value}"},
                        )
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            def reader():
                try:
                    for _ in range(100):
                        fg_events.outbox_delivery_snapshot()
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [
                threading.Thread(target=writer, args=(0,)),
                threading.Thread(target=writer, args=(20,)),
                threading.Thread(target=reader),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)
            self.assertFalse(any(thread.is_alive() for thread in threads), errors)
            self.assertEqual(errors, [])
            rows = fg_events._load_outbox()
            self.assertEqual(len(rows), 40)
            self.assertEqual(len({row["outbox_id"] for row in rows}), 40)
            self.assertEqual(fg_events.outbox_pending_count(), 40)


if __name__ == "__main__":
    unittest.main()
