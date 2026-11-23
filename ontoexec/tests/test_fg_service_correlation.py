"""D/E service-executions uses stable correlation.request_id from Idempotency-Key."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.errors import DeError
from app.fg_support import service_correlation_request_id


class ServiceCorrelationTests(unittest.TestCase):
    def test_request_id_equals_idempotency_key(self):
        self.assertEqual(service_correlation_request_id("idem-so1002-1"), "idem-so1002-1")

    def test_rejects_empty_key(self):
        with self.assertRaises(DeError) as ctx:
            service_correlation_request_id("   ")
        self.assertEqual(ctx.exception.code, "INVALID_REQUEST")


if __name__ == "__main__":
    unittest.main()