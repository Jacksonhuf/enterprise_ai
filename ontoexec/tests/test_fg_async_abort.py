"""DE_FG_ASYNC_ABORT cooperatively stops optional_validate_delay."""
from __future__ import annotations

import importlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch

from app.errors import DeError
from app.fg_api import app


class AsyncAbortTests(unittest.TestCase):
    def test_delay_aborts_when_signal_set(self):
        from app import config as de_config
        from app.fg_abort_signal import request_abort
        from app.fg_support import optional_validate_delay

        with tempfile.TemporaryDirectory() as tmp, \
                patch("app.fg_idempotency.DATA_DIR", Path(tmp)), \
                patch("app.config.DATA_DIR", Path(tmp)):
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "DE_FG_VALIDATE_DELAY_MS": "400",
                    "DE_FG_ASYNC_ABORT": "1",
                    "DE_DATA_DIR": tmp,
                },
                clear=False,
            ):
                importlib.reload(de_config)
                request_abort("svc_abort_unit")
                with self.assertRaises(DeError) as ctx:
                    optional_validate_delay("svc_abort_unit")
                self.assertEqual(ctx.exception.code, "EXECUTION_ERROR")
                self.assertEqual(ctx.exception.detail.get("abort_reason"), "cancel_signal")

    def test_cancel_accepted_when_in_flight_and_async_enabled(self):
        from app.fg_in_flight import service_execution_in_flight

        headers_cancel = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-abort-cancel-1",
            "X-Invocation-Purpose": "execution_cancel",
            "Idempotency-Key": "cancel-async-1",
        }

        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "decision": "ALLOW",
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                }

        with tempfile.TemporaryDirectory() as tmp, \
                patch("app.fg_idempotency.DATA_DIR", Path(tmp)), \
                patch("app.config.DATA_DIR", Path(tmp)):
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": "http://127.0.0.1:9",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_DATA_DIR": tmp,
                    "DE_FG_ASYNC_ABORT": "1",
                },
                clear=False,
            ):
                from app import config as de_config

                importlib.reload(de_config)
                with patch("app.fg_api.httpx.post", return_value=_Resp()):
                    with service_execution_in_flight("svc_async_abort", principal={"tenant_id": "42", "application_id": "app1", "actor_user_id": "u1"}, resource={"type": "SERVICE", "id": "svc-1", "actions": ["service.invoke"]}):
                        client = TestClient(app)
                        cancel = client.post(
                            "/internal/v1/service-executions/svc_async_abort/cancel",
                            json={"reason": "test_abort"},
                            headers=headers_cancel,
                        )
        self.assertEqual(cancel.status_code, 200)
        body = cancel.json()
        self.assertEqual(body.get("status"), "ACCEPTED")
        self.assertNotIn("downstream_abort_signaled", body)

    def test_async_service_execution_actually_reaches_canceled(self):
        from app import config as de_config
        from app.fg_support import ensure_data_plane

        root = Path(__file__).resolve().parents[1]
        marker = uuid.uuid4().hex
        headers = {
            "Authorization": "Bearer test-token",
            "X-Delegation-Token": "stub",
            "X-Request-ID": "async-abort-execution-" + marker,
            "X-Invocation-Purpose": "application_turn",
            "Idempotency-Key": "async-abort-execution-" + marker,
        }

        class _Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "decision": "ALLOW",
                    "active": True,
                    "policy_revision": "p1",
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": "u1",
                        "application_id": "app1",
                    },
                }

        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary) / "data"
            shutil.copytree(root / "data", data)
            with unittest.mock.patch.dict(
                os.environ,
                {
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": "http://127.0.0.1:9",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_FG_ASYNC_TASKS": "1",
                    "DE_FG_ASYNC_ABORT": "1",
                    "DE_FG_VALIDATE_DELAY_MS": "1500",
                    "DE_DATA_DIR": str(data),
                },
                clear=False,
            ):
                importlib.reload(de_config)
                ensure_data_plane()
                with patch("app.fg_api.httpx.post", side_effect=lambda *_a, **_k: _Resp()), \
                        patch("app.fg_events.httpx.post", side_effect=lambda *_a, **_k: _Resp()):
                    client = TestClient(app)
                    submit = client.post(
                        "/internal/v1/async-tasks",
                        json={
                            "operation": "SERVICE_EXECUTION",
                            "service_ref": {
                                "service_id": "replenishment-gap",
                                "version": "v1.1",
                            },
                            "channel": "INTERNAL_APPLICATION",
                            "arguments": {
                                "order_id": "SO1002",
                                "target_quantity": 350,
                            },
                            "correlation_context": {
                                "turn_id": "async-abort-turn-" + marker,
                                "application_release_id": "async-abort-release",
                                "assistant_message_id": "async-abort-message",
                                "tool_call_id": "async-abort-tool",
                            },
                        },
                        headers=headers,
                    )
                    self.assertEqual(submit.status_code, 200, submit.text)
                    task_id = submit.json()["task_id"]
                    poll_headers = {
                        **headers,
                        "X-Request-ID": "async-abort-poll-" + marker,
                        "X-Invocation-Purpose": "execution_recovery",
                    }
                    deadline = time.time() + 10
                    state = ""
                    while time.time() < deadline:
                        poll = client.get(
                            f"/internal/v1/async-tasks/{task_id}",
                            headers=poll_headers,
                        )
                        state = poll.json().get("state", "")
                        if state == "RUNNING":
                            break
                        time.sleep(0.05)
                    self.assertEqual(state, "RUNNING")
                    cancel_headers = {
                        **headers,
                        "X-Request-ID": "async-abort-cancel-" + marker,
                        "X-Invocation-Purpose": "execution_cancel",
                        "Idempotency-Key": "async-abort-cancel-" + marker,
                    }
                    cancel = client.post(
                        f"/internal/v1/async-tasks/{task_id}/cancel",
                        json={"reason": "user_stop"},
                        headers=cancel_headers,
                    )
                    self.assertEqual(cancel.status_code, 200, cancel.text)
                    self.assertEqual(cancel.json().get("status"), "CANCEL_ACCEPTED")
                    self.assertTrue(cancel.json().get("downstream_abort_signaled"))
                    deadline = time.time() + 5
                    while time.time() < deadline:
                        poll = client.get(
                            f"/internal/v1/async-tasks/{task_id}",
                            headers=poll_headers,
                        )
                        body = poll.json()
                        state = body.get("state", "")
                        if state in ("CANCELED", "FAILED", "SUCCEEDED"):
                            break
                        time.sleep(0.05)
                    self.assertEqual(state, "CANCELED", body)

    def test_network_process_async_cancel_reaches_canceled(self):
        root = Path(__file__).resolve().parents[1]
        marker = uuid.uuid4().hex

        class AuthHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("content-length", "0"))
                if length:
                    self.rfile.read(length)
                if self.path.endswith("/identity/introspect"):
                    body = {
                        "active": True,
                        "principal_context": {
                            "tenant_id": "42",
                            "actor_user_id": "u1",
                            "application_id": "app1",
                        },
                    }
                elif self.path.endswith("/authorization/check"):
                    body = {"decision": "ALLOW", "policy_revision": "p1"}
                else:
                    body = {"received": 0}
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_args):
                return

        def free_port():
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", 0))
                return int(sock.getsockname()[1])

        # Stop the worker before Windows removes its locked runtime files.
        with tempfile.TemporaryDirectory() as temporary:
            auth = ThreadingHTTPServer(("127.0.0.1", 0), AuthHandler)
            auth_thread = threading.Thread(target=auth.serve_forever, daemon=True)
            auth_thread.start()
            process = None
            try:
                port = free_port()
                data = Path(temporary) / "data"
                shutil.copytree(root / "data", data)
                env = {
                    **os.environ,
                    "COGNARA_SERVICE_TOKEN": "test-token",
                    "DE_FG_URL": f"http://127.0.0.1:{auth.server_address[1]}",
                    "DE_FG_DOWNSTREAM": "rules",
                    "DE_FG_ASYNC_TASKS": "1",
                    "DE_FG_ASYNC_ABORT": "1",
                    "DE_FG_VALIDATE_DELAY_MS": "1500",
                    "DE_DATA_DIR": str(data),
                }
                process = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "app.fg_api:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                    ],
                    cwd=root,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                base = f"http://127.0.0.1:{port}"
                deadline = time.time() + 20
                while time.time() < deadline:
                    try:
                        import urllib.request
                        with urllib.request.urlopen(base + "/healthz", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        pass
                    if process.poll() is not None:
                        self.fail("uvicorn exited before readiness")
                    time.sleep(0.1)
                else:
                    self.fail("uvicorn did not become ready")

                import httpx
                headers = {
                    "Authorization": "Bearer test-token",
                    "X-Delegation-Token": "stub",
                    "X-Request-ID": "network-abort-submit-" + marker,
                    "X-Invocation-Purpose": "application_turn",
                    "Idempotency-Key": "network-abort-submit-" + marker,
                }
                submit = httpx.post(
                    base + "/internal/v1/async-tasks",
                    headers=headers,
                    json={
                        "operation": "SERVICE_EXECUTION",
                        "service_ref": {
                            "service_id": "replenishment-gap",
                            "version": "v1.1",
                        },
                        "channel": "INTERNAL_APPLICATION",
                        "arguments": {
                            "order_id": "SO1002",
                            "target_quantity": 350,
                        },
                        "correlation_context": {
                            "turn_id": "network-abort-turn-" + marker,
                            "application_release_id": "network-abort-release",
                            "assistant_message_id": "network-abort-message",
                            "tool_call_id": "network-abort-tool",
                        },
                    },
                    timeout=10,
                )
                self.assertEqual(submit.status_code, 200, submit.text)
                task_id = submit.json()["task_id"]
                poll_headers = {
                    **headers,
                    "X-Request-ID": "network-abort-poll-" + marker,
                    "X-Invocation-Purpose": "execution_recovery",
                }
                deadline = time.time() + 10
                while time.time() < deadline:
                    state = httpx.get(
                        base + f"/internal/v1/async-tasks/{task_id}",
                        headers=poll_headers,
                        timeout=5,
                    ).json().get("state", "")
                    if state == "RUNNING":
                        break
                    time.sleep(0.05)
                self.assertEqual(state, "RUNNING")
                cancel_headers = {
                    **headers,
                    "X-Request-ID": "network-abort-cancel-" + marker,
                    "X-Invocation-Purpose": "execution_cancel",
                    "Idempotency-Key": "network-abort-cancel-" + marker,
                }
                cancel = httpx.post(
                    base + f"/internal/v1/async-tasks/{task_id}/cancel",
                    headers=cancel_headers,
                    json={"reason": "user_stop"},
                    timeout=5,
                )
                self.assertEqual(cancel.status_code, 200, cancel.text)
                self.assertEqual(cancel.json().get("status"), "CANCEL_ACCEPTED")
                self.assertTrue(cancel.json().get("downstream_abort_signaled"))
                deadline = time.time() + 5
                while time.time() < deadline:
                    body = httpx.get(
                        base + f"/internal/v1/async-tasks/{task_id}",
                        headers=poll_headers,
                        timeout=5,
                    ).json()
                    state = body.get("state", "")
                    if state in ("CANCELED", "FAILED", "SUCCEEDED"):
                        break
                    time.sleep(0.05)
                self.assertEqual(state, "CANCELED", body)
            finally:
                auth.shutdown()
                auth.server_close()
                auth_thread.join(timeout=2)
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
