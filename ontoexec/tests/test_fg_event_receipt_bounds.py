"""R13 event receipts enforce the documented 1 MiB response bound."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_events


class EventReceiptBoundsTests(unittest.TestCase):
    def test_oversized_receipt_is_rejected(self):
        response = httpx.Response(
            200,
            content=b"x" * (fg_events.MAX_EVENT_RECEIPT_BYTES + 1),
            request=httpx.Request("POST", "http://fg.invalid"),
        )
        with patch.dict(
            os.environ,
            {"COGNARA_SERVICE_TOKEN": "fixture-token"},
            clear=False,
        ), patch("app.fg_events.httpx.post", return_value=response):
            with self.assertRaisesRegex(ValueError, "too large"):
                fg_events._post_event(
                    "http://fg.invalid",
                    {},
                    "usage-events",
                    {"event_id": "event-1"},
                )


if __name__ == "__main__":
    unittest.main()
