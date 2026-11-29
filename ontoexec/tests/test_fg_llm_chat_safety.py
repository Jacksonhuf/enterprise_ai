"""R16: real-LLM demo fails closed without leaking provider details."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import api, llm_chat


class LLMChatSafetyTests(unittest.TestCase):
    def test_missing_key_does_not_call_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            post = Mock()
            with patch.dict(os.environ, {}, clear=True), patch.object(
                llm_chat,
                "ENV_FILE",
                Path(tmp) / "missing.env",
            ), patch.object(llm_chat.httpx, "post", post):
                with self.assertRaises(llm_chat.LLMConfigError):
                    llm_chat._chat([{"role": "user", "content": "private"}])

        post.assert_not_called()

    def test_provider_failures_use_a_generic_error(self):
        post = Mock(
            side_effect=httpx.ConnectError(
                "private-provider-host and private-token"
            )
        )
        with patch.object(llm_chat, "_key", return_value="private-token"), patch.object(
            llm_chat.httpx,
            "post",
            post,
        ):
            with self.assertRaises(llm_chat.LLMConfigError) as raised:
                llm_chat._chat([{"role": "user", "content": "question"}])

        self.assertEqual(post.call_count, 3)
        self.assertNotIn("private", str(raised.exception))

    def test_malformed_model_intents_fail_closed(self):
        cases = (
            "[]",
            '{"kind":"SERVICE"}',
            '{"kind":"SERVICE","service_id":"svc","input":[]}',
            '{"kind":"TASK","capability_type":"PRIVATE","asset_id":"asset","payload":{}}',
            '{"kind":"TASK","capability_type":"BASIC_RULE","asset_id":"asset","payload":[]}',
            '{"kind":"UNKNOWN"}',
        )
        with patch.object(
            llm_chat,
            "_catalog",
            return_value={"services": []},
        ):
            for raw in cases:
                with self.subTest(raw=raw), patch.object(
                    llm_chat,
                    "_chat",
                    return_value=raw,
                ):
                    with self.assertRaises(llm_chat.LLMConfigError):
                        llm_chat.ask_llm("问题")

    def test_nonfinite_model_json_fails_closed(self):
        with patch.object(
            llm_chat,
            "_catalog",
            return_value={"services": []},
        ), patch.object(
            llm_chat,
            "_chat",
            return_value='{"kind":"TASK","capability_type":"BASIC_RULE",'
            '"asset_id":"asset","payload":{"value":NaN}}',
        ):
            with self.assertRaises(llm_chat.LLMConfigError):
                llm_chat.ask_llm("问题")

    def test_api_falls_back_without_echoing_model_error(self):
        with patch.object(
            llm_chat,
            "ask_llm",
            side_effect=llm_chat.LLMConfigError("safe fallback"),
        ), patch(
            "demo.app.ask",
            return_value={"text": "deterministic"},
        ):
            out = api.demo_ask({"question": "问题"})

        self.assertEqual(out["text"], "deterministic")
        self.assertIn("LLM 未启用", out["fallback"])
        self.assertNotIn("private", out["fallback"])


if __name__ == "__main__":
    unittest.main()
