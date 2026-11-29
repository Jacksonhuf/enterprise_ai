"""Opt-in idle delivery preserves exclusivity, finite retry and shutdown boundaries."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_events as events, fg_event_worker as worker
from app.fg_sync_runtime import service_runtime


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.delenv("DE_FG_EVENT_OUTBOX_INTERVAL_SEC", raising=False)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "worker-test-token")
    return tmp_path / events.OUTBOX_NAME


def enqueue(name="event-1"):
    events.enqueue_outbox("usage-events", {}, {"event_id": name})


def test_disabled_by_default_without_thread_or_lease(queue, monkeypatch):
    thread, lease = Mock(side_effect=AssertionError("thread")), Mock(side_effect=AssertionError("lease"))
    monkeypatch.setattr(worker.threading, "Thread", thread)
    monkeypatch.setattr(worker, "acquire_service_lease", lease)
    with worker.event_delivery_runtime() as running: assert running is None
    assert not queue.exists()
    thread.assert_not_called(); lease.assert_not_called()


@pytest.mark.parametrize("value", ["-1", "3601", "1.5", "not-a-number"])
def test_invalid_interval_fails_closed(queue, monkeypatch, value):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_INTERVAL_SEC", value)
    with pytest.raises(ValueError): worker.event_delivery_interval()
    assert not queue.exists()


def test_enabled_worker_requires_exclusive_runtime(queue):
    with pytest.raises(RuntimeError, match="exclusive"):
        with worker.event_delivery_runtime(1): pass


def test_idle_worker_delivers_without_requests(queue, monkeypatch):
    enqueue()
    delivered = threading.Event()
    original = events.flush_event_outbox
    def flush(**kwargs):
        count = original(**kwargs)
        if count: delivered.set()
        return count
    monkeypatch.setattr(worker, "flush_event_outbox", flush)
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    with service_runtime(), worker.event_delivery_runtime(1):
        assert delivered.wait(4)
    assert events._load_outbox() == [] and post.call_count == 1


def test_draining_worker_holds_lease_and_stops_before_next_callback(queue, monkeypatch):
    enqueue("first"); enqueue("second")
    entered, release = threading.Event(), threading.Event()
    post = Mock()
    def blocking(*args):
        post(*args)
        entered.set()
        assert release.wait(5)
    monkeypatch.setattr(events, "_post_event", blocking)
    monkeypatch.setattr(worker, "_DRAIN_TIMEOUT_SECONDS", .02)
    thread = None
    try:
        with service_runtime():
            with worker.event_delivery_runtime(1) as thread:
                assert entered.wait(4)
                assert events.flush_event_outbox() == 0  # Foreground cannot overlap delivery.
        assert thread.is_alive()
        with pytest.raises(RuntimeError, match="single runtime"):
            with service_runtime(): pass
    finally:
        release.set()
        if thread: thread.join(timeout=4)
    assert not thread.is_alive() and post.call_count == 1
    assert [row["event"]["event_id"] for row in events._load_outbox()] == ["second"]
    with service_runtime(): pass  # Lease released only after actual drainage.


def test_worker_recovers_after_iteration_error_without_logging_details(queue, monkeypatch, caplog):
    enqueue()
    finished = threading.Event()
    original = events.flush_event_outbox
    attempts = []
    def flush(**kwargs):
        attempts.append(1)
        if len(attempts) == 1: raise ValueError("private-error-detail")
        count = original(**kwargs)
        finished.set()
        return count
    monkeypatch.setattr(worker, "flush_event_outbox", flush)
    monkeypatch.setattr(events, "_post_event", Mock())
    with service_runtime(), worker.event_delivery_runtime(1): assert finished.wait(5)
    assert events._load_outbox() == [] and len(attempts) == 2
    assert "iteration failed" in caplog.text and "private-error-detail" not in caplog.text


def test_worker_respects_future_retry_and_exhausted_records(queue, monkeypatch):
    for name in ["ready", "future", "exhausted"]: enqueue(name)
    rows = events._load_outbox()
    rows[1]["next_at"] = time.time() + 3600
    rows[2]["attempts"] = 8
    events._save_outbox(rows)
    done = threading.Event()
    original = events.flush_event_outbox
    def flush(**kwargs):
        count = original(**kwargs)
        done.set()
        return count
    monkeypatch.setattr(worker, "flush_event_outbox", flush)
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    with service_runtime(), worker.event_delivery_runtime(1): assert done.wait(4)
    assert post.call_count == 1
    assert [row["event"]["event_id"] for row in events._load_outbox()] == ["future", "exhausted"]


def test_stop_cancels_interval_before_first_tick(queue, monkeypatch):
    flush = Mock()
    monkeypatch.setattr(worker, "flush_event_outbox", flush)
    with service_runtime(), worker.event_delivery_runtime(1) as thread: pass
    assert not thread.is_alive()
    flush.assert_not_called()


def test_thread_start_failure_releases_duplicate_runtime_lease(queue, monkeypatch):
    with service_runtime():
        with monkeypatch.context() as patch:
            patch.setattr(worker.threading.Thread, "start", Mock(side_effect=RuntimeError("start failed")))
            with pytest.raises(RuntimeError, match="start failed"):
                with worker.event_delivery_runtime(1): pass
    with service_runtime(): pass


def test_sigkill_before_tick_then_new_worker_delivers_persisted_event(queue):
    enqueue()
    before = queue.read_bytes()
    accepted = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            event = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            accepted.append(event["event_id"])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"event_id": event["event_id"], "receipt_status": "ACCEPTED"}).encode())
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    script = """
import os,time,pathlib
from app.fg_sync_runtime import service_runtime
from app.fg_event_worker import event_delivery_runtime
from app.fg_events import _load_outbox
with service_runtime(),event_delivery_runtime(60 if os.environ['TEST_PHASE']=='hold' else 1):
    pathlib.Path(os.environ["TEST_READY"]).write_text(
        "ready",
        encoding="utf-8",
    )
    if os.environ['TEST_PHASE']=='hold': time.sleep(30)
    else:
        deadline=time.monotonic()+5
        while _load_outbox() and time.monotonic()<deadline: time.sleep(.02)
        assert _load_outbox()==[]
"""
    marker = queue.parent / "worker-ready"
    env = {**os.environ, "DE_DATA_DIR": str(queue.parent), "TEST_READY": str(marker),
           "DE_FG_URL": "http://127.0.0.1:" + str(server.server_port), "NO_PROXY": "127.0.0.1,localhost"}
    child = subprocess.Popen([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1], env={**env, "TEST_PHASE": "hold"})
    try:
        deadline = time.monotonic() + 5
        while not marker.exists() and child.poll() is None and time.monotonic() < deadline: time.sleep(.02)
        assert marker.exists()
        child.kill()
        assert child.wait(timeout=5) == -9 and queue.read_bytes() == before
        subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1],
                       env={**env, "TEST_PHASE": "resume"}, check=True, timeout=10)
        assert accepted == ["event-1"] and events._load_outbox() == []
    finally:
        if child.poll() is None: child.kill(); child.wait(timeout=5)
        server.shutdown(); server.server_close(); thread.join(timeout=5)
