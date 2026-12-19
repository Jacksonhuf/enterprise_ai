"""HTTP adapter failures use safe, contract-compatible error codes."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import d1
from app.adapters_http import HttpAuthAdapter, HttpC2Adapter
from app.errors import DeError


class HTTPAdapterTests(unittest.TestCase):
    def test_d1_g1_decision_reuses_correlation_request_id(self):
        decision = {
            "decision": "ALLOW",
            "reason": "allowed",
            "obligations": [],
        }
        gateway = patch("app.d1.resolver.g1")
        with gateway as g1:
            g1.return_value.decide.return_value = decision
            detail = d1._c_auth(
                {
                    "task_id": "task-1",
                    "capability_type": "BASIC_RULE",
                    "target": {"asset_id": "asset-1"},
                    "correlation_context": {
                        "request_id": "correlation-request-1",
                    },
                },
                {},
            )
        self.assertIn("ALLOW", detail)
        self.assertEqual(
            g1.return_value.decide.call_args.args[3]["request_id"],
            "correlation-request-1",
        )

    def test_adapters_forward_or_generate_safe_request_id(self):
        c2 = HttpC2Adapter("http://c2.example")
        c2_response = httpx.Response(
            200,
            json={
                "rows": [],
                "row_count": 0,
                "columns": [],
                "meta": {},
            },
            request=httpx.Request("POST", c2.base),
        )
        with patch(
            "app.adapters_http.httpx.post",
            return_value=c2_response,
        ) as post:
            c2.execute({}, {"request_id": "c2-request-1"})
        self.assertEqual(
            post.call_args.kwargs["headers"]["X-Request-ID"],
            "c2-request-1",
        )

        g1 = HttpAuthAdapter("http://g1.example")
        g1_response = httpx.Response(
            200,
            json={
                "decision": "ALLOW",
                "reason": "allowed",
                "obligations": [],
                "policy_id": "p1",
            },
            request=httpx.Request("POST", g1.base),
        )
        with patch(
            "app.adapters_http.httpx.post",
            return_value=g1_response,
        ) as post:
            decision = g1.decide({}, {}, "service.invoke", {
                "request_id": "bad id!",
            })
        self.assertEqual(decision["decision"], "ALLOW")
        self.assertRegex(
            post.call_args.kwargs["headers"]["X-Request-ID"],
            r"^request_[0-9a-f]{32}$",
        )

    def test_c2_timeout_is_execution_timeout_without_private_url(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        error = httpx.ReadTimeout(
            "timeout at http://private-c2.example",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", side_effect=error):
            with self.assertRaises(DeError) as result:
                adapter.execute({}, {})
        self.assertEqual(result.exception.code, "EXECUTION_TIMEOUT")
        self.assertTrue(result.exception.retryable)
        encoded = json.dumps(result.exception.to_dict())
        self.assertNotIn("private-c2", encoded)

    def test_c2_connection_failure_has_safe_execution_error(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        error = httpx.ConnectError(
            "connect http://private-c2.example",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", side_effect=error):
            with self.assertRaises(DeError) as result:
                adapter.execute({}, {})
        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertTrue(result.exception.retryable)
        encoded = json.dumps(result.exception.to_dict())
        self.assertNotIn("private-c2", encoded)

    def test_c2_explicit_rejections_keep_their_category_without_private_body(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        for status, code in ((400, "INVALID_REQUEST"), (401, "AUTHENTICATION_REQUIRED"), (403, "AUTHORIZATION_DENIED")):
            with self.subTest(status=status):
                response = httpx.Response(status, text="private downstream body")
                with patch("app.adapters_http.httpx.post", return_value=response):
                    with self.assertRaises(DeError) as result:
                        adapter.execute({}, {})
                self.assertEqual(result.exception.code, code)
                self.assertFalse(result.exception.retryable)
                self.assertNotIn("private", json.dumps(result.exception.to_dict()))

    def test_c2_http_504_is_execution_timeout_without_body(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        response = httpx.Response(
            504,
            text="private downstream body",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response):
            with self.assertRaises(DeError) as result:
                adapter.execute({}, {})
        self.assertEqual(result.exception.code, "EXECUTION_TIMEOUT")
        encoded = json.dumps(result.exception.to_dict())
        self.assertNotIn("private", encoded)

    def test_g1_failure_denies_without_exception_text(self):
        adapter = HttpAuthAdapter("http://private-g1.example")
        error = httpx.ConnectError(
            "connect http://private-g1.example",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", side_effect=error):
            decision = adapter.decide({}, {}, "service.invoke", {})
        self.assertEqual(decision["decision"], "DENY")
        self.assertEqual(decision["reason"], "G1 不可达，默认拒绝")
        self.assertNotIn("private-g1", json.dumps(decision))

    def test_g1_invalid_json_denies(self):
        adapter = HttpAuthAdapter("http://private-g1.example")
        response = httpx.Response(
            200,
            text="not-json",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response):
            decision = adapter.decide({}, {}, "service.invoke", {})
        self.assertEqual(decision["decision"], "DENY")
        self.assertNotIn("not-json", json.dumps(decision))

    def test_g1_non_object_json_denies(self):
        adapter = HttpAuthAdapter("http://private-g1.example")
        response = httpx.Response(
            200,
            json=["ALLOW"],
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response):
            decision = adapter.decide({}, {}, "service.invoke", {})
        self.assertEqual(decision["decision"], "DENY")

    def test_c2_invalid_json_is_safe_execution_error(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        response = httpx.Response(
            200,
            text="not-json",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response):
            with self.assertRaises(DeError) as result:
                adapter.execute({}, {})
        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.detail["adapter"], "c2-http")
        self.assertNotIn("not-json", json.dumps(result.exception.to_dict()))

    def test_c2_non_object_json_is_safe_execution_error(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        response = httpx.Response(
            200,
            json=["private-row"],
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response):
            with self.assertRaises(DeError) as result:
                adapter.execute({}, {})
        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.detail["adapter"], "c2-http")

    def test_c2_response_size_limit_rejects_oversized_body(self):
        adapter = HttpC2Adapter("http://private-c2.example")
        response = httpx.Response(
            200,
            content=b"1234",
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response), patch(
            "app.adapters_http.MAX_C2_RESPONSE_BYTES", 3
        ):
            with self.assertRaises(DeError) as result:
                adapter.execute({}, {})
        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.message, "C2 响应过大")

    def test_g1_response_size_limit_denies(self):
        adapter = HttpAuthAdapter("http://private-g1.example")
        response = httpx.Response(
            200,
            content=b'{"decision":"ALLOW"}',
            request=httpx.Request("POST", adapter.base),
        )
        with patch("app.adapters_http.httpx.post", return_value=response), patch(
            "app.adapters_http.MAX_G1_RESPONSE_BYTES", 3
        ):
            decision = adapter.decide({}, {}, "service.invoke", {})
        self.assertEqual(decision["decision"], "DENY")


if __name__ == "__main__":
    unittest.main()
