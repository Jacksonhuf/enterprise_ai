"""Core integrated order chain runs in an isolated subprocess without pytest."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/fg_integrated_orders_core.py"


class IntegratedOrdersCoreTests(unittest.TestCase):
    def test_repository_sql_order_chain_and_idempotency(self):
        process = subprocess.run(
            [sys.executable, str(SCRIPT)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(
            process.returncode,
            0,
            f"stdout={process.stdout}\nstderr={process.stderr}",
        )
        summary = json.loads(process.stdout.strip().splitlines()[-1])
        self.assertEqual(summary["status"], "PASS")
        self.assertEqual(summary["so1003_gap"], 0)
        self.assertEqual(summary["so1002_gap"], 180)
        self.assertEqual(summary["unknown_order"], "EMPTY")
        self.assertEqual(summary["idempotency_conflict"], 409)
        self.assertIs(summary["completed_lookup_rechecked"], True)
        self.assertIs(summary["cached_replay_rechecked"], True)
        self.assertIs(summary["cross_caller_steps_isolated"], True)
        self.assertEqual(summary["overtime_rate_cases"], 3)
        self.assertEqual(summary["unavailable_versions_fail_closed"], 2)
        self.assertEqual(summary["data_source"], "repository-sql")


if __name__ == "__main__":
    unittest.main()
