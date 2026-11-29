"""D3 result digests are complete canonical SHA-256 values."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import d3, upstream


class EvidenceIntegrityTests(unittest.TestCase):
    def test_result_digest_is_complete_canonical_sha256(self):
        value = {"z": 2, "a": 1, "中文": "值"}
        canonical = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
        expected = "sha256:" + hashlib.sha256(canonical).hexdigest()
        self.assertEqual(d3._digest(value), expected)
        self.assertRegex(expected, r"^sha256:[0-9a-f]{64}$")

    def test_upstream_file_digest_is_complete_sha256(self):
        raw = "上游资产\n".encode("utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "asset.ttl"
            path.write_bytes(raw)
            digest = upstream._sha(path)
        expected = "sha256:" + hashlib.sha256(raw).hexdigest()
        self.assertEqual(digest, expected)
        self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")

    def test_nonfinite_result_cannot_generate_digest(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                d3._digest({"value": value})


if __name__ == "__main__":
    unittest.main()
