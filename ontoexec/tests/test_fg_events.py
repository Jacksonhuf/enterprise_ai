"""R13 seed: event outbox enqueue and flush."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config
from app.fg_events import (
    OUTBOX_NAME,
    enqueue_outbox,
    flush_event_outbox,
    service_completion_events,
)


class FgEventOutboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        config.DATA_DIR = Path(self.tmp.name)

    def test_enqueue_and_flush_delivers(self):
        audit, usage = service_completion_events(
            {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1", "turn_id": "t1"},
            "replenishment-gap",
            "svc_exec_1",
            "exe_1",
        )
        hdrs = {"Authorization": "Bearer tok", "X-Delegation-Token": "deleg"}
        enqueue_outbox("audit-events", hdrs, audit)
        enqueue_outbox("usage-events", hdrs, usage)
        path = config.DATA_DIR / OUTBOX_NAME
        self.assertTrue(path.is_file())
        calls: list[str] = []

        class Resp:
            status_code = 200

            def raise_for_status(self):
                return None

        def fake_post(url, json, headers, timeout):
            calls.append(url)
            response = Resp()
            response.json = lambda: {"event_id": json["event_id"], "receipt_status": "ACCEPTED"}
            return response

        with patch.dict("os.environ", {"DE_FG_URL": "http://fg.test", "COGNARA_SERVICE_TOKEN": "tok"}):
            with patch("app.fg_events.httpx.post", side_effect=fake_post):
                n = flush_event_outbox(hdrs)
        self.assertEqual(n, 2)
        self.assertEqual(len(calls), 2)
        remaining = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(remaining, [])

    def test_flush_keeps_failed_entries(self):
        audit, _ = service_completion_events(
            {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1"},
            "replenishment-gap",
            "svc_exec_2",
            "exe_2",
        )
        enqueue_outbox("audit-events", {"Authorization": "Bearer tok"}, audit)

        def fail_post(*_a, **_k):
            raise OSError("down")

        with patch.dict("os.environ", {"DE_FG_URL": "http://fg.test", "COGNARA_SERVICE_TOKEN": "tok"}):
            with patch("app.fg_events.httpx.post", side_effect=fail_post):
                self.assertEqual(flush_event_outbox(), 0)
        row = json.loads((config.DATA_DIR / OUTBOX_NAME).read_text(encoding="utf-8").strip())
        self.assertEqual(row["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
