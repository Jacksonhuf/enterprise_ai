"""Development diagnostics must still enforce bounded reads."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api import app


class DevEndpointLimitTests(unittest.TestCase):
    def test_negative_and_oversized_limits_are_rejected(self):
        with patch.dict(os.environ, {"DE_DEV": "1"}, clear=False):
            client = TestClient(app)
            for limit in (-1, 0, 201):
                with self.subTest(limit=limit):
                    response = client.get(
                        "/dev/raw",
                        params={"entity": "WorkCenter", "limit": limit},
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(
                        response.json()["detail"]["error"]["code"],
                        "INVALID_REQUEST",
                    )


if __name__ == "__main__":
    unittest.main()
