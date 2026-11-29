"""File audit appends are serialized, flushed and strictly JSON encoded."""
from __future__ import annotations

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import adapters
from app.fg_json_store import loads_json


class FileAuditIntegrityTests(unittest.TestCase):
    def test_parallel_emits_produce_complete_unique_json_lines(self):
        errors = []
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            adapters,
            "DATA_DIR",
            Path(temporary),
        ):
            def writer(start):
                try:
                    for value in range(start, start + 20):
                        adapters.FileAuditAdapter().emit(
                            {
                                "event": "fixture",
                                "event_id": f"event-{value}",
                                "label": f"库存📦-{value}",
                            }
                        )
                except Exception as exc:  # pragma: no cover - surfaced below
                    errors.append(exc)

            threads = [
                threading.Thread(target=writer, args=(start,))
                for start in range(0, 100, 20)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)

            self.assertFalse(any(thread.is_alive() for thread in threads), errors)
            self.assertEqual(errors, [])
            path = Path(temporary) / "audit.jsonl"
            rows = [
                loads_json(line)
                for line in path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(rows), 100)
            self.assertEqual(
                len({row["event_id"] for row in rows}),
                100,
            )
            self.assertTrue(all(row["label"].startswith("库存📦") for row in rows))

    def test_invalid_event_is_rejected_before_append(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            adapters,
            "DATA_DIR",
            Path(temporary),
        ):
            path = Path(temporary) / "audit.jsonl"
            path.write_text('{"event":"existing"}\n', encoding="utf-8")
            before = path.read_bytes()

            with self.assertRaisesRegex(ValueError, "non-finite"):
                adapters.FileAuditAdapter().emit(
                    {"event": "invalid", "value": float("nan")}
                )

            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
