"""Event delivery carries a fresh safe request ID on every attempt."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_events


EVENT = {"event_id": "usage-event-1"}


class EventRequestIDTests(unittest.TestCase):
    def test_each_delivery_attempt_has_fresh_request_id(self):
        request_ids = []

        def callback(url, **kwargs):
            request_ids.append(kwargs["headers"]["X-Request-ID"])
            self.assertEqual(
                kwargs["headers"]["Idempotency-Key"],
                EVENT["event_id"],
            )
            return httpx.Response(
                200,
                json={
                    "event_id": EVENT["event_id"],
                    "receipt_status": "ACCEPTED",
                },
                request=httpx.Request("POST", url),
            )

        with patch.dict(
            os.environ,
            {"COGNARA_SERVICE_TOKEN": "event-token"},
        ), patch("app.fg_events.httpx.post", side_effect=callback):
            fg_events._post_event(
                "http://events.invalid",
                {},
                "usage-events",
                EVENT,
            )
            fg_events._post_event(
                "http://events.invalid",
                {},
                "usage-events",
                EVENT,
            )

        self.assertEqual(len(request_ids), 2)
        for request_id in request_ids:
            self.assertRegex(request_id, r"^event_[0-9a-f]{32}$")
        self.assertNotEqual(request_ids[0], request_ids[1])


if __name__ == "__main__":
    unittest.main()
