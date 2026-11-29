"""R16: exercise the LLM client protocol over a real loopback TCP socket."""
from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import llm_chat


class _ProviderHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        self.server.requests.append({
            "path": self.path,
            "headers": {key.lower(): value for key, value in self.headers.items()},
            "body": body,
        })
        if len(self.server.requests) == 1:
            content = json.dumps({
                "kind": "SERVICE",
                "service_id": "svc.test",
                "version": "1.0.0",
                "input": {"order_id": "SO1001"},
                "plan": "查询订单能否承诺",
            }, ensure_ascii=False)
        else:
            content = json.dumps({
                "reply": "SO1001 当前不能承诺，还缺 160 件。",
                "brief": {
                    "did": "核对了订单和库存",
                    "data": "使用了订单与库存快照",
                    "basis": "库存不足以覆盖需求",
                    "conclusion": "当前不能承诺",
                    "check": "可打开执行凭据核对",
                },
            }, ensure_ascii=False)
        raw = json.dumps({
            "choices": [{"message": {"content": content}}],
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_args):
        pass


class _ProviderServer(ThreadingHTTPServer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.requests = []


class LLMChatTCPTests(unittest.TestCase):
    def test_two_stage_llm_protocol_over_real_loopback(self):
        server = _ProviderServer(("127.0.0.1", 0), _ProviderHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with patch.object(llm_chat, "LLM_BASE", base), patch.object(
                llm_chat,
                "_key",
                return_value="tcp-test-token",
            ), patch.object(
                llm_chat,
                "_catalog",
                return_value={"services": [{
                    "service_id": "svc.test",
                    "inputs": ["order_id"],
                }]},
            ), patch.object(
                llm_chat.e_mod,
                "invoke",
                return_value={
                    "status": "SUCCESS",
                    "data": {"can_commit": False, "gap": 160},
                    "steps": [],
                    "evidence_refs": [],
                    "execution_ids": [],
                },
            ):
                result = llm_chat.ask_llm("SO1001 能不能承诺？")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(result["path"], "E")
        self.assertEqual(result["result"]["data"]["gap"], 160)
        self.assertIn("还缺 160 件", result["text"])
        self.assertEqual(result["brief"]["conclusion"], "当前不能承诺")
        self.assertEqual(len(server.requests), 2)
        for request in server.requests:
            self.assertEqual(request["path"], "/chat/completions")
            self.assertEqual(
                request["headers"]["authorization"],
                "Bearer tcp-test-token",
            )
            self.assertEqual(
                request["body"]["response_format"],
                {"type": "json_object"},
            )
            self.assertNotIn("x-delegation-token", request["headers"])
        self.assertIn(
            "SO1001 能不能承诺",
            server.requests[0]["body"]["messages"][-1]["content"],
        )


if __name__ == "__main__":
    unittest.main()
