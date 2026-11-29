"""R21 async poll configuration is validated instead of silently defaulted."""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fg_api
from app.fg_async_tasks import recommended_poll_interval_ms


class AsyncPollConfigTests(unittest.TestCase):
    def test_default_and_valid_intervals(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(recommended_poll_interval_ms(), 200)
        for raw, expected in (("50", 50), ("100", 100), ("5000", 5000)):
            with self.subTest(raw=raw), patch.dict(
                os.environ,
                {"DE_FG_ASYNC_POLL_MS": raw},
                clear=False,
            ):
                self.assertEqual(recommended_poll_interval_ms(), expected)

    def test_invalid_interval_is_rejected(self):
        for raw in ("not-a-number", "1.5", "49", "0", "-1"):
            with self.subTest(raw=raw), patch.dict(
                os.environ,
                {"DE_FG_ASYNC_POLL_MS": raw},
                clear=False,
            ), self.assertRaises(ValueError):
                recommended_poll_interval_ms()

    def test_startup_fails_before_runtime_for_invalid_interval(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            fg_api,
            "DATA_DIR",
            Path(tmp),
        ), patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "poll-config-token",
                "DE_FG_URL": "http://poll-config.invalid",
                "DE_FG_EVENT_OUTBOX_INTERVAL_SEC": "0",
                "DE_FG_EVENT_OUTBOX_BATCH_SIZE": "20",
                "DE_FG_ASYNC_POLL_MS": "invalid",
            },
            clear=False,
        ), self.assertRaisesRegex(ValueError, "DE_FG_ASYNC_POLL_MS"):
            asyncio.run(self._start())

    async def _start(self):
        async with fg_api.lifespan(fg_api.app):
            pass


if __name__ == "__main__":
    unittest.main()
