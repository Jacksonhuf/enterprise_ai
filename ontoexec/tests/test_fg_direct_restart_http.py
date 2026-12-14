"""Actual uvicorn/D execution SIGKILL before and after the real rule handler."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fg_idempotency import request_digest

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1",
         "application_release_id": "release1", "turn_id": "turn1"}
BODY = {
    "capability_type": "BASIC_RULE",
    "target": {"asset_id": "chip-gap-metric"},
    "payload": {
        "rule_ref": "rule.fg.so1002_replenishment",
        "inputs": {"order_id": "SO1002", "target_quantity": 350},
    },
    "correlation_context": {
        "turn_id": "turn1",
        "application_release_id": "release1",
        "assistant_message_id": "message1",
        "tool_call_id": "tool1",
    },
    "principal_context": OWNER,
}


@pytest.mark.parametrize("phase", ["before", "after"])
def test_real_direct_execution_sigkill_never_replays_unconfirmed_request(tmp_path, phase):
    class Callback(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if self.path.endswith("identity/introspect"):
                result = {"active": True, "principal_context": OWNER}
            elif self.path.endswith("authorization/check"):
                result = {"decision": "ALLOW"}
            else:
                self.send_error(404)
                return
            raw = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    callbacks = ThreadingHTTPServer(("127.0.0.1", 0), Callback)
    thread = threading.Thread(target=callbacks.serve_forever, daemon=True)
    thread.start()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    marker = tmp_path / "handler-entered.json"
    code = '''
import json, os, signal
from pathlib import Path
import uvicorn
from app import fg_api
original = fg_api.d.handle
def pause(env):
    result = None
    if os.environ["TEST_DIRECT_PHASE"] == "after":
        result = original(env)
        if result[1] != 200 or result[0].get("status") != "SUCCESS":
            raise RuntimeError(str(result))
    Path(os.environ["TEST_DIRECT_MARKER"]).write_text(
        json.dumps(result),
        encoding="utf-8",
    )
    signal.pause()
    return result
fg_api.d.handle = pause
uvicorn.run(fg_api.app, host="127.0.0.1", port=int(os.environ["TEST_DIRECT_PORT"]), log_level="warning")
'''
    repo = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "DE_DATA_DIR": str(tmp_path), "DE_FG_DOWNSTREAM": "rules",
           "DE_STARTUP_BOOTSTRAP": "1",
           "DE_FG_ASYNC_TASKS": "0", "COGNARA_SERVICE_TOKEN": "test-token",
           "DE_FG_URL": f"http://127.0.0.1:{callbacks.server_port}",
           "NO_PROXY": "127.0.0.1,localhost", "TEST_DIRECT_PHASE": phase,
           "TEST_DIRECT_MARKER": str(marker), "TEST_DIRECT_PORT": str(port),
           "PYTHONPATH": os.pathsep.join(
               filter(None, (repo, os.environ.get("PYTHONPATH")))
           )}
    processes, logs = [], []

    def start():
        log = (tmp_path / f"uvicorn-{len(processes)}.log").open("wb")
        logs.append(log)
        process = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=log, stderr=log)
        processes.append(process)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            assert process.poll() is None, (tmp_path / f"uvicorn-{len(processes)-1}.log").read_text(encoding="utf-8")
            try:
                if httpx.get(base + "/healthz", timeout=.5, trust_env=False).status_code == 200:
                    return process
            except httpx.HTTPError:
                pass
            time.sleep(.02)
        pytest.fail("uvicorn readiness timeout")

    def headers(purpose):
        return {"Authorization": "Bearer test-token", "X-Delegation-Token": "fixture",
                "X-Request-ID": "direct-restart-http-1",
                "X-Invocation-Purpose": purpose, "Idempotency-Key": "direct-crash-key"}

    def invoke():
        try:
            return httpx.post(base + "/internal/v1/executions", json=BODY,
                              headers=headers("application_turn"), timeout=15, trust_env=False)
        except httpx.HTTPError:
            return None

    def execution_count():
        with sqlite3.connect(tmp_path / "platform.db") as database:
            return database.execute("select count(*) from de_execution").fetchone()[0]

    try:
        process = start()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(invoke)
            deadline = time.monotonic() + 10
            while not marker.exists() and time.monotonic() < deadline:
                if pending.done():
                    pytest.fail(f"handler did not reach crash boundary: {pending.result()}")
                time.sleep(.02)
            assert marker.exists(), "direct handler never reached crash boundary"
            if phase == "after":
                assert json.loads(marker.read_text(encoding="utf-8"))[0]["status"] == "SUCCESS"
            process.send_signal(signal.SIGKILL)
            assert process.wait(timeout=10) == -signal.SIGKILL
            assert pending.result(timeout=5) is None
        before = execution_count()
        assert before == (1 if phase == "after" else 0)
        marker.unlink()
        journal_before = json.loads((tmp_path / "fg_in_flight.json").read_text(encoding="utf-8"))
        assert len(journal_before) == 1 and next(iter(journal_before.values()))["state"] == "RUNNING"
        start()
        journal_after = json.loads((tmp_path / "fg_in_flight.json").read_text(encoding="utf-8"))
        assert next(iter(journal_after.values()))["state"] == "INTERRUPTED"
        response = invoke()
        assert response.status_code == 409, response.text
        lookup = httpx.post(base + "/internal/v1/execution-requests/lookup", json={
            "operation": "DIRECT_EXECUTION", "idempotency_key": "direct-crash-key", "request_digest": request_digest(BODY)},
            headers=headers("execution_recovery"), timeout=5, trust_env=False)
        assert lookup.status_code == 200, lookup.text
        assert lookup.json() == {"operation": "DIRECT_EXECUTION", "state": "UNKNOWN", "safe_to_resubmit_same_key": False}
        assert execution_count() == before
        assert not marker.exists(), "business handler re-entered after restart"
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
        for log in logs:
            log.close()
        callbacks.shutdown()
        callbacks.server_close()
        thread.join(timeout=5)
