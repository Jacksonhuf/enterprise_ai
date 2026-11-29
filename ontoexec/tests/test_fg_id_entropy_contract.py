"""D/E generated correlation identifiers retain full UUID entropy."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import d3, fg_events


class IdentifierEntropyTests(unittest.TestCase):
    def test_d3_ids_use_full_uuid_hex(self):
        for prefix in ("exe", "evd"):
            with self.subTest(prefix=prefix):
                value = d3.new_id(prefix)
                self.assertRegex(
                    value,
                    rf"^{prefix}_[0-9a-f]{{32}}$",
                )

    def test_default_completion_event_sid_uses_full_uuid_hex(self):
        captured = []
        with patch(
            "app.fg_events._enqueue_outbox_batch",
            side_effect=lambda _headers, batch: captured.extend(batch),
        ), patch(
            "app.fg_events.flush_event_outbox",
            return_value=0,
        ), patch.dict(
            os.environ,
            {"DE_FG_URL": "http://callback.invalid"},
        ):
            fg_events.deliver_service_completion_events(
                {},
                {
                    "tenant_id": "42",
                    "actor_user_id": "u1",
                    "application_id": "app1",
                },
                "svc-1",
                "exe-1",
            )
        sid = captured[0][1]["correlation"]["service_execution_id"]
        self.assertRegex(sid, r"^svc_[0-9a-f]{32}$")


if __name__ == "__main__":
    unittest.main()
