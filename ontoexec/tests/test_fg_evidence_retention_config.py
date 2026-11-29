"""Evidence retention is explicit, bounded and checked before destructive purge."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import d3


class EvidenceRetentionConfigTests(unittest.TestCase):
    def test_retention_days_accepts_only_bounded_integers(self):
        for raw, expected in (("0", 0), ("30", 30), ("3650", 3650)):
            with self.subTest(raw=raw), patch.dict(
                os.environ,
                {"DE_EVIDENCE_RETAIN_DAYS": raw},
                clear=False,
            ):
                self.assertEqual(d3.evidence_retain_days(), expected)

        for raw in ("-1", "3651", "1.5", "days"):
            with self.subTest(raw=raw), patch.dict(
                os.environ,
                {"DE_EVIDENCE_RETAIN_DAYS": raw},
                clear=False,
            ), self.assertRaisesRegex(ValueError, "0 to 3650"):
                d3.evidence_retain_days()

    def test_direct_purge_rejects_invalid_days_before_store_access(self):
        for days in (-1, 3651, 1.5, True):
            with self.subTest(days=days), patch(
                "app.d3.store.purge_evidence_before"
            ) as purge:
                with self.assertRaisesRegex(ValueError, "0 to 3650"):
                    d3.purge(days)
                purge.assert_not_called()


if __name__ == "__main__":
    unittest.main()
