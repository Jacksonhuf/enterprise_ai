"""R13 outbox retry and receipt validation over real local TCP."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_events as events


class _OutboxHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        event = json.loads(
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
        )
        self.server.requests.append(
            {
                "path": self.path,
                "event_id": event.get("event_id"),
                "authorization": self.headers.get("Authorization"),
                "idempotency": self.headers.get("Idempotency-Key"),
            }
        )
        mode = self.server.mode
        if (
            self.server.fail_event_id
            and event.get("event_id") == self.server.fail_event_id
        ):
            self._write(429, {"error": "retry this event"})
            return
        if mode == "rate_limit":
            self._write(429, {"error": "retry"})
            return
        if mode == "invalid_json":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"not-json")
            return
        receipt_status = "DUPLICATE" if mode == "duplicate" else "ACCEPTED"
        receipt_event = (
            "different-event"
            if mode == "wrong_event"
            else event.get("event_id")
        )
        self._write(
            200,
            {
                "event_id": receipt_event,
                "receipt_status": receipt_status,
            },
        )

    def _write(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def log_message(self, *_):
        pass


class _OutboxServer(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = "accept"
        self.fail_event_id = None
        self.requests = []


class OutboxTCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = _OutboxServer(("127.0.0.1", 0), _OutboxHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temporary.name)
        self.config_data = patch.object(config, "DATA_DIR", self.data_dir)
        self.config_data.start()
        self.env = patch.dict(
            os.environ,
            {
                "DE_DATA_DIR": self.temporary.name,
                "DE_FG_URL": f"http://127.0.0.1:{self.server.server_port}",
                "COGNARA_SERVICE_TOKEN": "outbox-tcp-token",
                "NO_PROXY": "127.0.0.1,localhost",
            },
            clear=False,
        )
        self.env.start()
        self.server.mode = "accept"
        self.server.fail_event_id = None
        self.server.requests.clear()
        events.enqueue_outbox(
            "usage-events",
            {},
            {"event_id": "event-tcp-1", "count": 1},
        )

    def tearDown(self):
        self.env.stop()
        self.config_data.stop()
        self.temporary.cleanup()

    def flush(self):
        rows = events._load_outbox()
        for row in rows:
            row["next_at"] = 0
        events._save_outbox(rows)
        return events.flush_event_outbox()

    def test_429_then_accepted_retries_the_original_event(self):
        self.server.mode = "rate_limit"
        self.assertEqual(self.flush(), 0)
        row = events._load_outbox()[0]
        self.assertEqual(row["attempts"], 1)
        self.assertGreater(row["next_at"], 0)

        self.server.mode = "accept"
        self.assertEqual(self.flush(), 1)
        self.assertEqual(events._load_outbox(), [])
        self.assertEqual(
            [request["event_id"] for request in self.server.requests],
            ["event-tcp-1", "event-tcp-1"],
        )
        self.assertTrue(
            all(
                request["idempotency"] == "event-tcp-1"
                and request["authorization"] == "Bearer outbox-tcp-token"
                for request in self.server.requests
            )
        )

    def test_duplicate_receipt_is_success(self):
        self.server.mode = "duplicate"
        self.assertEqual(self.flush(), 1)
        self.assertEqual(events._load_outbox(), [])

    def test_invalid_success_receipts_remain_pending(self):
        for mode in ("invalid_json", "wrong_event"):
            with self.subTest(mode=mode):
                if not events._load_outbox():
                    events.enqueue_outbox(
                        "usage-events",
                        {},
                        {"event_id": "event-tcp-1", "count": 1},
                    )
                self.server.mode = mode
                self.assertEqual(self.flush(), 0)
                rows = events._load_outbox()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["attempts"], 1)
                events._save_outbox([])

    def test_repeated_429_reaches_exhausted_without_extra_attempts(self):
        self.server.mode = "rate_limit"
        for _ in range(8):
            self.assertEqual(self.flush(), 0)

        rows = events._load_outbox()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["attempts"], 8)
        snapshot = events.outbox_delivery_snapshot()
        self.assertEqual(snapshot["outbox_exhausted"], 1)
        self.assertEqual(snapshot["outbox_delivery_status"], "EXHAUSTED")

        attempts_before = len(self.server.requests)
        self.assertEqual(self.flush(), 0)
        self.assertEqual(len(self.server.requests), attempts_before)

    def test_one_failure_preserves_only_the_failed_event(self):
        events.enqueue_outbox(
            "audit-events",
            {},
            {"event_id": "event-tcp-2", "outcome": "success"},
        )
        events.enqueue_outbox(
            "usage-events",
            {},
            {"event_id": "event-tcp-3", "count": 1},
        )
        self.server.fail_event_id = "event-tcp-1"

        self.assertEqual(self.flush(), 2)
        remaining = events._load_outbox()
        self.assertEqual(
            [row["event"]["event_id"] for row in remaining],
            ["event-tcp-1"],
        )
        self.assertEqual(remaining[0]["attempts"], 1)
        self.assertEqual(
            [request["event_id"] for request in self.server.requests],
            ["event-tcp-1", "event-tcp-2", "event-tcp-3"],
        )

        self.server.fail_event_id = None
        self.assertEqual(self.flush(), 1)
        self.assertEqual(events._load_outbox(), [])
        self.assertEqual(
            [request["event_id"] for request in self.server.requests],
            [
                "event-tcp-1",
                "event-tcp-2",
                "event-tcp-3",
                "event-tcp-1",
            ],
        )

    def test_batch_limit_defers_unselected_events_without_attempt_cost(self):
        events.enqueue_outbox(
            "audit-events",
            {},
            {"event_id": "event-tcp-2", "outcome": "success"},
        )
        events.enqueue_outbox(
            "usage-events",
            {},
            {"event_id": "event-tcp-3", "count": 1},
        )
        with patch.dict(
            os.environ,
            {"DE_FG_EVENT_OUTBOX_BATCH_SIZE": "2"},
            clear=False,
        ):
            self.assertEqual(self.flush(), 2)
            remaining = events._load_outbox()
            self.assertEqual(
                [row["event"]["event_id"] for row in remaining],
                ["event-tcp-3"],
            )
            self.assertEqual(remaining[0]["attempts"], 0)
            self.assertEqual(
                [request["event_id"] for request in self.server.requests],
                ["event-tcp-1", "event-tcp-2"],
            )

            self.assertEqual(self.flush(), 1)
        self.assertEqual(events._load_outbox(), [])
        self.assertEqual(
            [request["event_id"] for request in self.server.requests],
            ["event-tcp-1", "event-tcp-2", "event-tcp-3"],
        )


if __name__ == "__main__":
    unittest.main()
