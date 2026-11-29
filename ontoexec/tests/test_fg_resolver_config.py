"""R21 C2/G1 adapter modes reject unknown values and unsafe URLs."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import resolver
from app.fg_api import _validate_startup_config


class ResolverConfigTests(unittest.TestCase):
    def test_defaults_and_http_modes_are_valid(self):
        with patch.dict(os.environ, {}, clear=True):
            resolver.validate_config()
        for updates in (
            {
                "DE_C2_MODE": "http",
                "DE_C2_URL": "http://127.0.0.1:8041",
                "DE_G1_MODE": "http",
                "DE_G1_URL": "https://g1.example/base",
            },
            {
                "DE_C2_MODE": "mock",
                "DE_C2_URL": "not-used-in-mock",
                "DE_G1_MODE": "mock",
                "DE_G1_URL": "ftp://ignored",
            },
        ):
            with self.subTest(updates=updates), patch.dict(
                os.environ,
                updates,
                clear=True,
            ):
                resolver.validate_config()

    def test_http_mode_requires_explicit_url(self):
        cases = (
            ("DE_C2_MODE", "DE_C2_URL", resolver.c2),
            ("DE_G1_MODE", "DE_G1_URL", resolver.g1),
        )
        for mode, url_name, factory in cases:
            with self.subTest(mode=mode), patch.dict(
                os.environ,
                {mode: "http", url_name: "   "},
                clear=True,
            ), self.assertRaisesRegex(RuntimeError, url_name):
                resolver.validate_config()
            with self.subTest(factory=factory.__name__), patch.dict(
                os.environ,
                {mode: "http"},
                clear=True,
            ):
                resolver.reset()
                with self.assertRaisesRegex(RuntimeError, url_name):
                    factory()

    def test_unknown_modes_are_rejected(self):
        for name in ("DE_C2_MODE", "DE_G1_MODE"):
            with self.subTest(name=name), patch.dict(
                os.environ,
                {name: "unknown"},
                clear=True,
            ), self.assertRaisesRegex(RuntimeError, name):
                resolver.validate_config()

    def test_unsafe_http_urls_are_rejected(self):
        cases = (
            ("DE_C2_MODE", "DE_C2_URL", "ftp://c2.example"),
            ("DE_C2_MODE", "DE_C2_URL", "http://user:pass@c2.example"),
            ("DE_G1_MODE", "DE_G1_URL", "http://"),
            ("DE_G1_MODE", "DE_G1_URL", "http://g1.example/?token=x"),
            ("DE_G1_MODE", "DE_G1_URL", "http://g1.example/#fragment"),
        )
        for mode, url_name, url in cases:
            with self.subTest(url=url), patch.dict(
                os.environ,
                {mode: "http", url_name: url},
                clear=True,
            ), self.assertRaisesRegex(RuntimeError, url_name):
                resolver.validate_config()

    def test_fg_startup_validation_uses_resolver_rules(self):
        with patch.dict(
            os.environ,
            {
                "COGNARA_SERVICE_TOKEN": "resolver-config-token",
                "DE_FG_URL": "http://fg.example",
                "DE_FG_DOWNSTREAM": "integrated",
                "DE_C2_MODE": "invalid",
            },
            clear=True,
        ), self.assertRaisesRegex(RuntimeError, "DE_C2_MODE"):
            _validate_startup_config()


if __name__ == "__main__":
    unittest.main()
