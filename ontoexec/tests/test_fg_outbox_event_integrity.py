"""R13 outbox rejects non-standard or excessively nested event JSON."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_events


class OutboxEventIntegrityTests(unittest.TestCase):
    def test_enqueue_rejects_nonfinite_event_without_creating_queue(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            config,
            "DATA_DIR",
            Path(temporary),
        ):
            with self.assertRaisesRegex(ValueError, "non-finite"):
                fg_events.enqueue_outbox(
                    "usage-events",
                    {},
                    {
                        "event_id": "usage-nonfinite",
                        "count": float("nan"),
                    },
                )

            self.assertFalse(fg_events._outbox_path().exists())

    def test_load_rejects_nonfinite_or_deep_event_payloads(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            config,
            "DATA_DIR",
            Path(temporary),
        ):
            path = fg_events._outbox_path()
            path.write_text(
                '{"outbox_id":"finite-record","kind":"usage-events",'
                '"headers":{},"event":{"event_id":"usage-1","count":NaN},'
                '"attempts":0,"next_at":0}\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "non-finite"):
                fg_events._load_outbox()

            nested = {"value": "leaf"}
            for _ in range(fg_events.MAX_EVENT_JSON_DEPTH):
                nested = {"value": nested}
            path.write_text(
                json.dumps(
                    {
                        "outbox_id": "deep-record",
                        "kind": "usage-events",
                        "headers": {},
                        "event": {
                            "event_id": "usage-deep",
                            "payload": nested,
                        },
                        "attempts": 0,
                        "next_at": 0,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "deeply nested"):
                fg_events._load_outbox()

    def test_load_rejects_duplicate_event_keys_instead_of_last_value_winning(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            config,
            "DATA_DIR",
            Path(temporary),
        ):
            path = fg_events._outbox_path()
            path.write_text(
                '{"outbox_id":"duplicate-event","kind":"usage-events",'
                '"headers":{},"event":{"event_id":"usage-first",'
                '"event_id":"usage-second"},"attempts":0,"next_at":0}\n',
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "Duplicate key"):
                fg_events._load_outbox()


if __name__ == "__main__":
    unittest.main()
