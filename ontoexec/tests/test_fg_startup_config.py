"""R21 startup security configuration rejects ambiguous values."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fg_api import _validate_startup_config


BASE = {
    "COGNARA_SERVICE_TOKEN": "startup-config-token",
    "DE_FG_URL": "http://127.0.0.1:8080",
    "DE_FG_DOWNSTREAM": "rules",
    "DE_FG_ASYNC_TASKS": "0",
}


class StartupConfigTests(unittest.TestCase):
    def check(self, **updates):
        with patch.dict(os.environ, {**BASE, **updates}, clear=True):
            _validate_startup_config()

    def reject(self, message, **updates):
        with patch.dict(os.environ, {**BASE, **updates}, clear=True):
            with self.assertRaisesRegex(RuntimeError, message):
                _validate_startup_config()

    def test_valid_http_and_https_configuration(self):
        for callback in (
            "http://localhost:8080",
            "https://fg.example",
            "https://fg.example/base/path",
        ):
            for downstream in ("rules", "integrated"):
                with self.subTest(callback=callback, downstream=downstream):
                    self.check(
                        DE_FG_URL=callback,
                        DE_FG_DOWNSTREAM=downstream,
                    )

    def test_blank_token_and_unsafe_urls_are_rejected(self):
        for token in ("", " token", "token "):
            with self.subTest(token=token):
                self.reject("COGNARA_SERVICE_TOKEN", COGNARA_SERVICE_TOKEN=token)
        for callback in (
            "",
            "ftp://fg.example",
            "http://",
            "http://user:pass@fg.example",
            "http://fg.example/?token=x",
            "http://fg.example/#fragment",
        ):
            with self.subTest(callback=callback):
                self.reject("DE_FG_URL", DE_FG_URL=callback)

    def test_unknown_modes_are_rejected(self):
        self.reject("DE_FG_DOWNSTREAM", DE_FG_DOWNSTREAM="remote")
        self.reject(
            "DE_STARTUP_BOOTSTRAP",
            DE_STARTUP_BOOTSTRAP="sometimes",
        )
        self.reject("DE_FG_ASYNC_TASKS", DE_FG_ASYNC_TASKS="sometimes")
        self.reject("DE_FG_ASYNC_ABORT", DE_FG_ASYNC_ABORT="sometimes")


if __name__ == "__main__":
    unittest.main()
