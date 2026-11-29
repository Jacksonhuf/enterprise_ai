"""D/E runtime timestamps use UTC RFC3339 with a zero offset."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import d, d3, e


class TimestampContractTests(unittest.TestCase):
    def test_runtime_timestamp_helpers_are_utc(self):
        for name, factory in (
            ("d", d._now),
            ("d3", d3._now),
            ("e", e._now),
        ):
            with self.subTest(name=name):
                value = factory()
                parsed = datetime.fromisoformat(value)
                self.assertEqual(
                    parsed.utcoffset(),
                    timezone.utc.utcoffset(None),
                )
                self.assertTrue(value.endswith("+00:00"))


if __name__ == "__main__":
    unittest.main()
