"""R13 local single-runtime queue: concurrency, atomic writes and hard exit."""
from concurrent.futures import ThreadPoolExecutor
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
from app import config, fg_events as events


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "fixture-token")
    return tmp_path / events.OUTBOX_NAME


def enqueue(number):
    events.enqueue_outbox("usage-events", {}, {"event_id": "usage-" + str(number)})


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.parametrize("duplicate_event", [False, True])
def test_enqueue_during_delivery_survives_snapshot_commit(queue, monkeypatch, failure, duplicate_event):
    enqueue(1)
    entered, release = threading.Event(), threading.Event()
    def post(*_):
        entered.set()
        assert release.wait(5)
        if failure: raise OSError("callback offline")
    monkeypatch.setattr(events, "_post_event", post)
    with ThreadPoolExecutor(2) as pool:
        flushing = pool.submit(events.flush_event_outbox)
        assert entered.wait(5)
        try:
            # Enqueue must not wait for the callback network request.
            pool.submit(enqueue, 1 if duplicate_event else 2).result(timeout=2)
            assert events.outbox_pending_count() == (1 if duplicate_event else 2)
            assert events.flush_event_outbox() == 0  # No second concurrent delivery.
        finally:
            release.set()
        assert flushing.result(timeout=5) == (0 if failure else 1)
    saved = rows(queue)
    second = "usage-1" if duplicate_event else "usage-2"
    assert [r["event"]["event_id"] for r in saved] == (
        ["usage-1"] if failure and duplicate_event
        else ["usage-1", second] if failure
        else [] if duplicate_event
        else [second]
    )
    if saved:
        assert saved[-1]["attempts"] == (1 if duplicate_event else 0)
    if failure:
        assert next(r for r in saved if r["event"]["event_id"] == "usage-1")["attempts"] == 1


def test_parallel_enqueues_do_not_lose_or_truncate_records(queue):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(enqueue, range(40)))
    saved = rows(queue)
    assert len(saved) == len({r["outbox_id"] for r in saved}) == 40
    assert {r["event"]["event_id"] for r in saved} == {"usage-" + str(n) for n in range(40)}
    assert events.outbox_pending_count() == 40


@pytest.mark.parametrize("fault", ["replace", "fsync"])
@pytest.mark.parametrize("operation", ["enqueue", "ack"])
def test_atomic_failure_keeps_prior_queue_and_stable_retry(queue, monkeypatch, fault, operation):
    enqueue(1)
    before = queue.read_bytes()
    posted = []
    monkeypatch.setattr(events, "_post_event", lambda _b, _h, _k, event: posted.append(event["event_id"]))
    with monkeypatch.context() as patch:
        patch.setattr(events.os, fault, Mock(side_effect=OSError("disk fault")))
        with pytest.raises(OSError):
            enqueue(2) if operation == "enqueue" else events.flush_event_outbox()
    assert queue.read_bytes() == before
    assert list(queue.parent.glob("fg_event_outbox-*.tmp")) == []
    assert events.flush_event_outbox() == 1
    assert posted == (["usage-1", "usage-1"] if operation == "ack" else ["usage-1"])
    assert rows(queue) == []


@pytest.mark.parametrize("content", [b'{"broken":', b'[]\n',
    b'{"kind":"usage-events","event":{},"headers":{},"attempts":0}\n'])
def test_corrupt_queue_is_preserved_and_never_overwritten(queue, monkeypatch, content):
    queue.write_bytes(content)
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    for action in [lambda: enqueue(2), events.flush_event_outbox, events.outbox_pending_count]:
        with pytest.raises(ValueError): action()
        assert queue.read_bytes() == content
    post.assert_not_called()


def test_legacy_identity_persisted_before_callback_and_retry_bound_preserved(queue, monkeypatch):
    original = {"kind": "usage-events", "event": {"event_id": "legacy"}, "headers": {}, "attempts": 7, "next_at": 0}
    deferred = {**original, "event": {"event_id": "future"}, "attempts": 0, "next_at": time.time() + 3600}
    queue.write_text(
        json.dumps(original) + "\n" + json.dumps(deferred) + "\n",
        encoding="utf-8",
    )
    observed = []
    def fail(*_):
        saved = rows(queue)
        assert all(row.get("outbox_id") for row in saved)
        observed.append(saved[0]["outbox_id"])
        raise OSError("offline")
    monkeypatch.setattr(events, "_post_event", fail)
    assert events.flush_event_outbox() == 0
    assert rows(queue)[0]["attempts"] == events.MAX_OUTBOX_ATTEMPTS
    assert events.outbox_pending_count() == 1
    assert events.flush_event_outbox() == 0
    assert len(observed) == 1 and rows(queue)[0]["outbox_id"] == observed[0]


def test_legacy_migration_write_failure_prevents_callback(queue, monkeypatch):
    queue.write_text(
        json.dumps(
            {
                "kind": "usage-events",
                "event": {"event_id": "legacy"},
                "headers": {},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    before = queue.read_bytes()
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    monkeypatch.setattr(events.os, "replace", Mock(side_effect=OSError("disk fault")))
    with pytest.raises(OSError): events.flush_event_outbox()
    assert queue.read_bytes() == before
    post.assert_not_called()


def test_sigkill_after_callback_before_ack_replays_same_event_after_restart(queue):
    enqueue(1)
    before = queue.read_bytes()
    received = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.headers["Idempotency-Key"], body["event_id"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"event_id": body["event_id"], "receipt_status": "ACCEPTED"}).encode())
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    marker = queue.parent / "before-ack"
    script = """
import os,pathlib,threading
from app import config,fg_events
config.DATA_DIR=pathlib.Path(os.environ['TEST_OUTBOX_DIR'])
original=fg_events._save_outbox
def save(rows):
    if not rows and os.environ.get('TEST_PAUSE_ACK') == '1':
        (config.DATA_DIR / "before-ack").write_text(
            "ready",
            encoding="utf-8",
        )
        threading.Event().wait(30)
    original(rows)
fg_events._save_outbox=save
assert fg_events.flush_event_outbox() == 1
"""
    env = {**os.environ, "TEST_OUTBOX_DIR": str(queue.parent), "TEST_PAUSE_ACK": "1",
           "DE_FG_URL": "http://127.0.0.1:" + str(server.server_port), "NO_PROXY": "127.0.0.1,localhost"}
    child = subprocess.Popen([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1], env=env)
    try:
        deadline = time.monotonic() + 10
        while not marker.exists() and time.monotonic() < deadline and child.poll() is None:
            time.sleep(.02)
        assert marker.exists(), "child did not reach post-callback boundary"
        child.kill()
        assert child.wait(timeout=5) == -9
        assert queue.read_bytes() == before
        env["TEST_PAUSE_ACK"] = "0"
        subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1], env=env, check=True, timeout=10)
        assert received == [("usage-1", "usage-1"), ("usage-1", "usage-1")]
        assert rows(queue) == []
    finally:
        if child.poll() is None: child.kill(); child.wait(timeout=5)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
