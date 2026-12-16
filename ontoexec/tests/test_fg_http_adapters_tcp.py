"""Local real-TCP tests for C2/G1 HTTP adapters."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters_http import HttpAuthAdapter, HttpC2Adapter
from app.errors import DeError


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
        )
        if self.path == "/c2/v1/semantic-query":
            mode = body.get("query_ir", {}).get("mode")
            if mode == "echo_auth":
                self._write(
                    200,
                    {
                        "rows": [{
                            "authorization": self.headers.get("Authorization", ""),
                            "delegation": self.headers.get("X-Delegation-Token", ""),
                        }],
                        "row_count": 1,
                        "columns": [{"name": "authorization", "data_type": "STRING"}],
                        "meta": {"duration_ms": 1},
                    },
                )
                return
            if mode == "timeout_504":
                self._write(504, {"error": "private timeout"})
                return
            if mode == "failed_500":
                self._write(500, {"error": "private failure"})
                return
            if mode == "redirect":
                self._write(
                    302,
                    {
                        "rows": [{"value": "redirected"}],
                        "row_count": 1,
                    },
                )
                return
            if mode == "bad_rows":
                self._write(200, {"rows": "not-a-list", "row_count": 1})
                return
            if mode == "bad_count":
                self._write(200, {"rows": [{"value": 1}], "row_count": "1"})
                return
            if mode == "failed_bad_error":
                self._write(200, {"status": "FAILED", "error": "private"})
                return
            if mode == "invalid_json":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"not-json")
                return
            if body.get("query_ir", {}).get("mode") == "echo_principal":
                self._write(
                    200,
                    {
                        "rows": [{"principal": body.get("principal_context") or {}}],
                        "row_count": 1,
                        "columns": [{"name": "principal", "data_type": "STRING"}],
                        "meta": {"duration_ms": 1},
                    },
                )
                return
            if mode in ("bound", "wrong_call", "wrong_config", "missing_scope", "invalid_pagination"):
                ir = body["query_ir"]
                meta = {"config": ir["config"], "call_id": ir["call_id"],
                        "scope_ref": "authorized-scope", "mapping_revision": 2,
                        "has_more": True,
                        "generated": {"submitted_sparql_digest": "a" * 64}}
                if mode == "wrong_call":
                    meta["call_id"] = "different-call"
                if mode == "wrong_config":
                    meta["config"] = {**meta["config"], "digest": "b" * 64}
                if mode == "missing_scope":
                    meta.pop("scope_ref")
                if mode == "invalid_pagination":
                    meta["has_more"] = "false"
                self._write(200, {"rows": [{"value": "7"}], "row_count": 1,
                                  "columns": ["value"], "meta": meta})
                return
            if body.get("query_ir", {}).get("delay"):
                time.sleep(0.25)
            payload = {
                "rows": [{"value": 7}],
                "row_count": 1,
                "columns": [{"name": "value", "data_type": "INTEGER"}],
                "meta": {
                    "generated": {"sparql_digest": "sha256:tcp-fixture"},
                    "duration_ms": 2,
                },
            }
            self._write(200, payload)
            return

        if self.path == "/g/v1/decide":
            action = body.get("action")
            if action == "deny_503":
                self._write(503, {"error": "private upstream"})
                return
            if action == "invalid_json":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"not-json")
                return
            if action == "redirect":
                self._write(
                    302,
                    {
                        "decision": "ALLOW",
                        "policy_id": "redirect-policy",
                        "obligations": [],
                    },
                )
                return
            if action == "unknown_decision":
                self._write(200, {"decision": "MAYBE"})
                return
            if action == "missing_reason":
                self._write(200, {"decision": "ALLOW", "obligations": []})
                return
            if action == "bad_obligations":
                self._write(
                    200,
                    {
                        "decision": "ALLOW",
                        "obligations": "private",
                    },
                )
                return
            self._write(
                200,
                {
                    "decision": "ALLOW",
                    "reason": "allow fixture",
                    "policy_id": "g1-tcp-fixture",
                    "obligations": [],
                },
            )
            return

        self._write(404, {"error": "not found"})

    def _write(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (OSError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def log_message(self, *_):
        pass


class HTTPAdapterTCPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(
            target=cls.server.serve_forever,
            daemon=True,
        )
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.env = patch.dict(
            os.environ,
            {"NO_PROXY": "127.0.0.1,localhost"},
            clear=False,
        )
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_c2_success_over_real_tcp_is_normalized(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        result = adapter.execute(
            {"query_ir": {"kind": "fixture"}},
            {"principal": {"user_id": "u1"}},
        )

        self.assertEqual(result["row_count"], 1)
        self.assertEqual(result["rows"], [{"value": 7}])
        self.assertEqual(result["raw_ref"], "sha256:tcp-fixture")

    def test_c2_requires_receipt_bound_to_the_exact_governed_query(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        config = {"key": {"asset_id": "a" * 32, "mapping_id": "fixture"},
                  "revision": 1, "digest": "a" * 64}
        ctx = {"asset": {"config_ref": config}, "call_id": "test-call"}
        result = adapter.execute({"query_ir": {"mode": "bound"}}, ctx)
        self.assertEqual(result["c2"]["config"], config)
        self.assertEqual(result["c2"]["call_id"], "test-call")
        self.assertEqual(result["c2"]["scope_ref"], "authorized-scope")
        self.assertEqual(result["c2"]["mapping_revision"], 2)
        self.assertEqual(result["c2"]["submitted_sparql_digest"], "a" * 64)
        self.assertIs(result["c2"]["has_more"], True)
        for mode in ("wrong_call", "wrong_config", "missing_scope", "invalid_pagination"):
            with self.subTest(mode=mode), self.assertRaises(DeError) as error:
                adapter.execute({"query_ir": {"mode": mode}}, ctx)
            self.assertEqual(error.exception.code, "EXECUTION_ERROR")

    def test_c2_timeout_over_real_tcp_is_controlled(self):
        adapter = HttpC2Adapter(self.base, timeout=0.05)
        with self.assertRaises(DeError) as result:
            adapter.execute({"query_ir": {"delay": True}}, {})

        self.assertEqual(result.exception.code, "EXECUTION_TIMEOUT")
        self.assertTrue(result.exception.retryable)
        self.assertNotIn(self.base, json.dumps(result.exception.to_dict()))

    def test_c2_request_timeout_extends_beyond_adapter_default(self):
        adapter = HttpC2Adapter(self.base, timeout=0.05)
        result = adapter.execute(
            {"query_ir": {"delay": True}},
            {"timeout_ms": 1000},
        )

        self.assertEqual(result["row_count"], 1)

    def test_c2_http_timeout_and_server_errors_over_real_tcp(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        with self.assertRaises(DeError) as timeout:
            adapter.execute({"query_ir": {"mode": "timeout_504"}}, {})
        with self.assertRaises(DeError) as failed:
            adapter.execute({"query_ir": {"mode": "failed_500"}}, {})

        self.assertEqual(timeout.exception.code, "EXECUTION_TIMEOUT")
        self.assertEqual(failed.exception.code, "EXECUTION_ERROR")
        self.assertNotIn("private", json.dumps(timeout.exception.to_dict()))
        self.assertNotIn("private", json.dumps(failed.exception.to_dict()))

    def test_c2_invalid_json_over_real_tcp_is_controlled(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        with self.assertRaises(DeError) as result:
            adapter.execute({"query_ir": {"mode": "invalid_json"}}, {})

        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertNotIn("not-json", json.dumps(result.exception.to_dict()))

    def test_c2_oversized_response_over_real_tcp_is_rejected(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        with patch("app.adapters_http.MAX_C2_RESPONSE_BYTES", 3):
            with self.assertRaises(DeError) as result:
                adapter.execute({"query_ir": {}}, {})

        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.message, "C2 响应过大")

    def test_c2_redirect_with_valid_json_is_not_accepted(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        with self.assertRaises(DeError) as result:
            adapter.execute({"query_ir": {"mode": "redirect"}}, {})

        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertEqual(result.exception.detail["status"], 302)
        self.assertNotIn("redirected", json.dumps(result.exception.to_dict()))

    def test_c2_malformed_rows_and_counts_are_rejected(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        for mode in ("bad_rows", "bad_count"):
            with self.subTest(mode=mode), self.assertRaises(DeError) as result:
                adapter.execute({"query_ir": {"mode": mode}}, {})
            self.assertEqual(result.exception.code, "EXECUTION_ERROR")
            self.assertEqual(result.exception.message, "C2 响应格式无效")

    def test_c2_failed_error_shape_is_sanitized(self):
        adapter = HttpC2Adapter(self.base, timeout=1)
        with self.assertRaises(DeError) as result:
            adapter.execute({"query_ir": {"mode": "failed_bad_error"}}, {})

        self.assertEqual(result.exception.code, "EXECUTION_ERROR")
        self.assertNotIn("private", json.dumps(result.exception.to_dict()))

    def test_g1_non_success_over_real_tcp_fails_closed(self):
        adapter = HttpAuthAdapter(self.base, timeout=1)
        decision = adapter.decide({}, {}, "deny_503", {})

        self.assertEqual(decision["decision"], "DENY")
        self.assertNotIn("private upstream", json.dumps(decision))

    def test_g1_invalid_json_over_real_tcp_fails_closed(self):
        adapter = HttpAuthAdapter(self.base, timeout=1)
        decision = adapter.decide({}, {}, "invalid_json", {})

        self.assertEqual(decision["decision"], "DENY")
        self.assertNotIn("not-json", json.dumps(decision))

    def test_g1_oversized_response_over_real_tcp_fails_closed(self):
        adapter = HttpAuthAdapter(self.base, timeout=1)
        with patch("app.adapters_http.MAX_G1_RESPONSE_BYTES", 3):
            decision = adapter.decide({}, {}, "allow", {})

        self.assertEqual(decision["decision"], "DENY")

    def test_g1_redirect_with_valid_json_fails_closed(self):
        adapter = HttpAuthAdapter(self.base, timeout=1)
        decision = adapter.decide({}, {}, "redirect", {})

        self.assertEqual(decision["decision"], "DENY")
        self.assertNotIn("ALLOW", json.dumps(decision))

    def test_g1_invalid_decision_shape_fails_closed(self):
        adapter = HttpAuthAdapter(self.base, timeout=1)
        for action in ("unknown_decision", "bad_obligations", "missing_reason"):
            with self.subTest(action=action):
                decision = adapter.decide({}, {}, action, {})
            self.assertEqual(decision["decision"], "DENY")
            self.assertNotIn("private", json.dumps(decision))

    def test_d2_dispatch_forwards_principal_context_to_http_c2(self):
        from app import d2, resolver

        adapter = HttpC2Adapter(self.base, timeout=1)
        principal = {
            "user_id": "u_planner",
            "tenant_id": "42",
            "application_id": "app-r19",
        }
        resolved = {
            "envelope": {
                "task_id": "task-principal-check",
                "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                "target": {"asset_id": "asset:supplychain.customer_order"},
                "payload": {"query_ir": {"mode": "echo_principal"}},
                "correlation_context": {"request_id": "req-principal-check"},
                "principal_context": principal,
            },
            "obligations": [],
            "limit": 10,
        }
        with patch.object(resolver, "c2", return_value=adapter):
            result = d2.dispatch(resolved)

        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["data"]["rows"][0]["principal"], principal)
        self.assertEqual(result["data"]["columns"], ["principal"])

    def test_d2_dispatch_normalizes_structured_u06_columns_for_contract_validation(self):
        from app import contracts, d2, resolver

        adapter = HttpC2Adapter(self.base, timeout=1)
        resolved = {
            "envelope": {
                "task_id": "task-columns-normalize",
                "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                "target": {"asset_id": "asset:supplychain.customer_order"},
                "payload": {"query_ir": {"mode": "echo_principal"}},
                "correlation_context": {"request_id": "req-columns-normalize"},
                "principal_context": {"user_id": "u1", "tenant_id": "1"},
            },
            "obligations": [],
            "limit": 10,
        }
        with patch.object(resolver, "c2", return_value=adapter):
            result = d2.dispatch(resolved)

        self.assertEqual(result["data"]["columns"], ["principal"])
        contracts.result(
            {
                "task_id": "task-columns-normalize",
                "execution_id": "exe_columns_normalize",
                "status": result["status"],
                "data": result["data"],
                "error": None,
                "meta": {
                    "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                    "capability_version": "1.0.0",
                    "asset_id": "asset:supplychain.customer_order",
                    "duration_ms": 5,
                },
                "evidence_ref": "evd_columns_normalize",
            }
        )

    def test_d2_dispatch_applies_request_timeout_to_tcp_c2(self):
        from app import d2, resolver

        adapter = HttpC2Adapter(self.base, timeout=0.05)
        resolved = {
            "envelope": {
                "task_id": "task-timeout-forwarding",
                "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                "target": {"asset_id": "asset:supplychain.customer_order"},
                "payload": {"query_ir": {"delay": True}},
            },
            "obligations": [],
            "limit": 10,
            "timeout_ms": 1000,
        }
        with patch.object(resolver, "c2", return_value=adapter):
            result = d2.dispatch(resolved)

        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["data"]["row_count"], 1)

    def test_d2_dispatch_forwards_trusted_delegation_headers_to_c2(self):
        from types import SimpleNamespace
        from app import d2, resolver
        from app.fg_context import authorization

        adapter = HttpC2Adapter(self.base, timeout=1)
        auth = SimpleNamespace(headers={
            "Authorization": "Bearer fg-service-token",
            "X-Delegation-Token": "signed-delegation",
            "X-Request-ID": "request-auth-forward",
        })
        token = authorization.set(auth)
        try:
            resolved = {
                "envelope": {
                    "task_id": "task-auth-forward",
                    "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                    "target": {"asset_id": "62c8b0ca15f840aca61cc627fd7fc2f6"},
                    "payload": {"query_ir": {"mode": "echo_auth"}},
                    "correlation_context": {"request_id": "req-auth-forward"},
                    "principal_context": {"tenant_id": "3", "actor_user_id": "u1"},
                },
                "obligations": [],
                "limit": 10,
            }
            with patch.object(resolver, "c2", return_value=adapter), patch.dict(
                os.environ, {"DE_FG_DOWNSTREAM": "integrated"}
            ):
                result = d2.dispatch(resolved)
        finally:
            authorization.reset(token)

        self.assertEqual(result["status"], "SUCCESS")
        self.assertEqual(result["data"]["rows"][0]["authorization"], "Bearer fg-service-token")
        self.assertEqual(result["data"]["rows"][0]["delegation"], "signed-delegation")

    def test_task_result_contract_accepts_execution_timeout(self):
        from app import contracts

        payload = {
            "task_id": "task-timeout-check",
            "execution_id": "exe_timeout_check",
            "status": "FAILED",
            "data": None,
            "error": {
                "code": "EXECUTION_TIMEOUT",
                "message": "c2 adapter timeout",
                "stage": "D2",
                "retryable": True,
            },
            "meta": {
                "capability_type": "RELATIONAL_SEMANTIC_QUERY",
                "capability_version": "1.0.0",
                "asset_id": "asset:supplychain.customer_order",
                "duration_ms": 12,
            },
            "evidence_ref": "evd_timeout_check",
        }
        contracts.result(payload)

    def test_scenario_database_status_available_with_upstream_schema(self):
        import tempfile
        from app import scenario, upstream

        src_dir = Path(__file__).resolve().parents[1] / "data" / "upstream_src"
        self.assertTrue((src_dir / "create-database.sql").exists())
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "upstream.db"
            with patch.object(upstream, "UPSTREAM_DB", db_path), patch.object(
                upstream, "_unpacked", return_value=src_dir
            ):
                built = upstream.build_db(force=True)
                self.assertTrue(built.get("ok"), built)
                self.assertEqual(scenario.database_status(), "AVAILABLE")


if __name__ == "__main__":
    unittest.main()
