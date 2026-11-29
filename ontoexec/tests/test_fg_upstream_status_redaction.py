"""Upstream status exposes data file names, never private absolute paths."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import api, scenario, upstream


class UpstreamStatusRedactionTests(unittest.TestCase):
    def test_status_document_exposes_only_database_basename(self):
        with tempfile.TemporaryDirectory(prefix="private-upstream-root-") as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            database = Path(tmp) / "upstream.db"
            with patch.object(upstream, "_unpacked", return_value=source), patch.object(
                upstream,
                "_counts",
                return_value={},
            ), patch.object(upstream, "UPSTREAM_DB", database):
                result = upstream.status()
        self.assertTrue(result["available"])
        self.assertEqual(result["db"], "upstream.db")
        self.assertNotIn("private-upstream-root", str(result))

    def test_http_status_redacts_patched_private_database_path(self):
        with tempfile.TemporaryDirectory(prefix="private-status-http-") as tmp:
            root = Path(tmp)
            upstream_db = root / "upstream.db"
            scenario_db = root / "scenario.db"
            with patch.object(
                upstream,
                "status",
                return_value={
                    "available": True,
                    "db": str(upstream_db),
                    "root": root.name,
                },
            ), patch.object(
                upstream,
                "UPSTREAM_DB",
                upstream_db,
            ), patch.object(
                scenario,
                "CSV_DB",
                scenario_db,
            ), patch.object(
                scenario,
                "use_upstream",
                return_value=False,
            ), patch.object(
                scenario,
                "source",
                return_value="local-csv",
            ):
                response = TestClient(api.app).get("/upstream/v1/status")
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertEqual(body["db"], "scenario.db")
            self.assertEqual(body["mapping"]["db"], "scenario.db")
            self.assertNotIn("private-status-http", response.text)


if __name__ == "__main__":
    unittest.main()
