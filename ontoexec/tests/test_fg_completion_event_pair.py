"""R13: completion audit and usage are durable before either callback."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_events as events

PRINCIPAL = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1", "turn_id": "turn1"}


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "fixture-token")
    return tmp_path / events.OUTBOX_NAME


def complete():
    events.deliver_service_completion_events({}, PRINCIPAL, "replenishment-gap", "execution-1")


def test_both_completion_events_are_persisted_before_first_callback(queue, monkeypatch):
    posted = []
    def post(_base, _headers, kind, event):
        saved = events._load_outbox()
        assert len(saved) == 2
        assert {row["kind"] for row in saved} == {"audit-events", "usage-events"}
        assert next(row["event"] for row in saved if row["kind"] == kind) == event
        posted.append(event["event_id"])
    monkeypatch.setattr(events, "_post_event", post)
    complete()
    assert len(posted) == 2 and posted[0].removeprefix("audit-") == posted[1].removeprefix("usage-")
    assert queue.read_text(encoding="utf-8") == ""


@pytest.mark.parametrize("fault", ["fsync", "replace"])
def test_pair_write_failure_preserves_prior_queue_and_sends_nothing(queue, monkeypatch, fault):
    events.enqueue_outbox("usage-events", {}, {"event_id": "prior"})
    before = queue.read_bytes()
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    monkeypatch.setattr(events.os, fault, Mock(side_effect=OSError("disk fault")))
    with pytest.raises(OSError): complete()
    assert queue.read_bytes() == before
    assert list(queue.parent.glob("fg_event_outbox-*.tmp")) == []
    post.assert_not_called()


@pytest.mark.parametrize("failed_kind", ["audit-events", "usage-events"])
def test_one_failed_callback_retains_only_its_original_event(queue, monkeypatch, failed_kind):
    posted = []
    def post(_b, _h, kind, event):
        posted.append(event["event_id"])
        if kind == failed_kind: raise OSError("offline")
    monkeypatch.setattr(events, "_post_event", post)
    complete()
    saved = events._load_outbox()
    assert len(saved) == 1 and saved[0]["kind"] == failed_kind and saved[0]["attempts"] == 1
    original = saved[0]["event"]["event_id"]
    assert original in posted
    saved[0]["next_at"] = 0
    events._save_outbox(saved)
    monkeypatch.setattr(events, "_post_event", lambda _b, _h, _k, event: posted.append(event["event_id"]))
    assert events.flush_event_outbox() == 1
    assert posted[-1] == original and queue.read_text(encoding="utf-8") == ""


def test_busy_flusher_cannot_prevent_completion_pair_persistence(queue, monkeypatch):
    events.enqueue_outbox("usage-events", {}, {"event_id": "prior"})
    entered, release = threading.Event(), threading.Event()
    posted = []
    def post(_b, _h, _k, event):
        posted.append(event["event_id"])
        entered.set()
        assert release.wait(5)
    monkeypatch.setattr(events, "_post_event", post)
    with ThreadPoolExecutor(1) as pool:
        flushing = pool.submit(events.flush_event_outbox)
        assert entered.wait(5)
        try:
            complete()
            assert len(events._load_outbox()) == 3
        finally:
            release.set()
        assert flushing.result(timeout=5) == 1
    assert len(events._load_outbox()) == 2
    assert events.flush_event_outbox() == 2
    assert len(posted) == 3 and queue.read_text(encoding="utf-8") == ""


def test_sigkill_between_completion_callbacks_retains_both_original_events(queue):
    entered, release = threading.Event(), threading.Event()
    hold_usage = threading.Event()
    hold_usage.set()
    accepted, attempts = {}, []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path.endswith("usage-events") and hold_usage.is_set():
                entered.set()
                release.wait(10)
                self.close_connection = True
                return
            event_id = body["event_id"]
            status = "DUPLICATE" if event_id in accepted else "ACCEPTED"
            accepted[event_id] = body
            attempts.append((event_id, status))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"event_id": event_id, "receipt_status": status}).encode())
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    script = """
import os,pathlib
from app import config,fg_events as e
config.DATA_DIR=pathlib.Path(os.environ['TEST_PAIR_DIR'])
if os.environ['TEST_PAIR_PHASE']=='first':
    e.deliver_service_completion_events({}, {'tenant_id':'42','actor_user_id':'u1','application_id':'app1','turn_id':'turn1'}, 'replenishment-gap','execution-1')
else:
    assert e.flush_event_outbox()==2
    assert e._load_outbox()==[]
"""
    env = {**os.environ, "TEST_PAIR_DIR": str(queue.parent), "TEST_PAIR_PHASE": "first",
           "DE_FG_URL": "http://127.0.0.1:" + str(server.server_port), "NO_PROXY": "127.0.0.1,localhost"}
    child = subprocess.Popen([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1], env=env)
    try:
        assert entered.wait(10), "sender did not reach the second callback"
        child.kill()
        assert child.wait(timeout=5) == -9
        saved = events._load_outbox()
        assert len(saved) == 2 and len(accepted) == 1
        original = {row["event"]["event_id"]: row["event"] for row in saved}
        hold_usage.clear()
        release.set()
        env["TEST_PAIR_PHASE"] = "retry"
        subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1], env=env, check=True, timeout=10)
        assert accepted == original
        assert [status for _, status in attempts] == ["ACCEPTED", "DUPLICATE", "ACCEPTED"]
        assert queue.read_text(encoding="utf-8") == ""
    finally:
        if child.poll() is None: child.kill(); child.wait(timeout=5)
        release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
