"""D/E smoke cannot pass when a critical local store is unavailable."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SMOKE_PATH = Path(__file__).resolve().parents[1] / "scripts/fg_de_smoke.py"
SPEC = importlib.util.spec_from_file_location("fg_de_smoke_gate", SMOKE_PATH)
assert SPEC is not None and SPEC.loader is not None
SMOKE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SMOKE)


def _health(async_status="DISABLED"):
    return {
        "status": "UP",
        "fg_downstream": "rules-only",
        "outbox_total": 0,
        "outbox_pending": 0,
        "outbox_retry_ready": 0,
        "outbox_retry_waiting": 0,
        "outbox_exhausted": 0,
        "outbox_delivery_status": "CLEAR",
        "async_task_store_status": async_status,
        "completion_cache_status": "AVAILABLE",
        "completion_event_recovery_pending": 0,
        "sync_journal_store_status": "AVAILABLE",
        "cancel_request_store_status": "AVAILABLE",
        "cancel_intent_store_status": "AVAILABLE",
        "abort_signal_store_status": "DISABLED",
        "context_receipt_store_status": "AVAILABLE",
        "platform_database_status": "AVAILABLE",
        "scenario_database_status": "NOT_REQUIRED",
    }


class SmokeHealthGateTests(unittest.TestCase):
    def test_clear_outbox_and_available_stores_pass(self):
        SMOKE._assert_outbox_drained(_health("DISABLED"))
        SMOKE._assert_outbox_drained(_health("AVAILABLE"))
        health = _health()
        health["abort_signal_store_status"] = "AVAILABLE"
        SMOKE._assert_outbox_drained(health)
        health["abort_signal_store_status"] = "UNAVAILABLE"
        with self.assertRaises(RuntimeError):
            SMOKE._assert_outbox_drained(health)

    def test_missing_or_unavailable_store_statuses_fail(self):
        required = (
            "status",
            "async_task_store_status",
            "completion_cache_status",
            "completion_event_recovery_pending",
            "sync_journal_store_status",
            "cancel_request_store_status",
            "cancel_intent_store_status",
            "context_receipt_store_status",
            "platform_database_status",
            "scenario_database_status",
        )
        for field in required:
            for mutation in ("missing", "unavailable", "wrong_type"):
                health = _health()
                if mutation == "missing":
                    health.pop(field)
                elif mutation == "unavailable":
                    health[field] = "UNAVAILABLE"
                else:
                    health[field] = True
                with self.subTest(field=field, mutation=mutation), self.assertRaises(
                    RuntimeError
                ):
                    SMOKE._assert_outbox_drained(health)

    def test_integrated_mode_requires_business_database(self):
        health = _health()
        health["fg_downstream"] = "integrated"
        health["scenario_database_status"] = "AVAILABLE"
        SMOKE._assert_outbox_drained(health)
        health["scenario_database_status"] = "NOT_REQUIRED"
        with self.assertRaises(RuntimeError):
            SMOKE._assert_outbox_drained(health)


if __name__ == "__main__":
    unittest.main()
