"""Concurrent cancellation under one idempotency key cannot cross targets."""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, fg_api, fg_cancel, fg_idempotency
from app.errors import DeError


OWNER = {
    "tenant_id": "42",
    "actor_user_id": "u1",
    "application_id": "app1",
}
RESOURCE = {"type": "SERVICE", "id": "replenishment-gap", "actions": ["service.invoke"]}


class CancelOperationLockTests(unittest.TestCase):
    def test_same_key_concurrent_targets_have_one_replay_and_one_conflict(self):
        auth = Mock()
        auth.principal = OWNER
        request = SimpleNamespace(headers={
            "idempotency-key": "shared-cancel-key",
            "x-request-id": "cancel-operation-lock-1",
        })

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            config, "DATA_DIR", Path(tmp)
        ), patch.object(
            fg_idempotency, "DATA_DIR", Path(tmp)
        ), patch(
            "app.fg_recovery.authorize_execution_record",
            return_value=None,
        ):
            for target in ("exe-a", "exe-b"):
                fg_idempotency.save_completed(
                    fg_idempotency.owner_key(OWNER),
                    "DIRECT_EXECUTION",
                    f"record-{target}",
                    "sha256:" + "a" * 64,
                    {"status": "SUCCESS"},
                    execution_id=target,
                    principal=OWNER,
                    resource=RESOURCE,
                )

            original_record = fg_cancel.record

            def slow_record(key, body):
                time.sleep(0.05)
                return original_record(key, body)

            barrier = threading.Barrier(2)
            results = []
            errors = []

            def run(target):
                barrier.wait(timeout=5)
                try:
                    results.append(
                        fg_api._cancel_handler(
                            request,
                            auth,
                            target,
                            "DIRECT_EXECUTION",
                            {"reason": "user_stop"},
                        )
                    )
                except DeError as exc:
                    errors.append(exc)

            with patch("app.fg_cancel.record", side_effect=slow_record):
                threads = [
                    threading.Thread(target=run, args=(target,))
                    for target in ("exe-a", "exe-b")
                ]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=5)

            self.assertFalse(any(thread.is_alive() for thread in threads))
            self.assertEqual(len(results), 1)
            self.assertEqual(len(errors), 1)
            self.assertIn(results[0]["target_id"], ("exe-a", "exe-b"))
            self.assertEqual(errors[0].code, "IDEMPOTENCY_CONFLICT")
            self.assertEqual(fg_cancel._key_locks, {})


if __name__ == "__main__":
    unittest.main()
