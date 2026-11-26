"""Each flush has a finite attempt budget; pending and concurrent records survive."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api, fg_events as events


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fg_api, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.delenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", raising=False)
    monkeypatch.setattr(events.time, "time", lambda: 100)
    return tmp_path / events.OUTBOX_NAME


def enqueue(name):
    events.enqueue_outbox("usage-events", {}, {"event_id": name})


def test_default_twenty_attempts_progresses_through_large_backlog(queue, monkeypatch):
    for n in range(50): enqueue("event-" + str(n))
    sent = []
    monkeypatch.setattr(events, "_post_event", lambda _b, _h, _k, event: sent.append(event["event_id"]))
    assert events.event_delivery_batch_size() == 20
    assert events.flush_event_outbox() == 20 and len(events._load_outbox()) == 30
    assert all(row["attempts"] == 0 for row in events._load_outbox())
    assert events.flush_event_outbox() == 20 and len(events._load_outbox()) == 10
    assert events.flush_event_outbox() == 10 and events._load_outbox() == []
    assert sent == ["event-" + str(n) for n in range(50)]


def test_configured_one_attempt_is_used_by_successful_flushes(queue, monkeypatch):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "1")
    for name in ["first", "second", "third"]: enqueue(name)
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    assert events.flush_event_outbox() == 1 and post.call_count == 1
    assert [row["event"]["event_id"] for row in events._load_outbox()] == ["second", "third"]


def test_future_and_exhausted_rows_do_not_consume_attempt_budget(queue, monkeypatch):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "1")
    for name in ["future", "exhausted", "ready", "later"]: enqueue(name)
    rows = events._load_outbox()
    rows[0]["next_at"] = 101
    rows[1]["attempts"] = 8
    events._save_outbox(rows)
    sent = []
    monkeypatch.setattr(events, "_post_event", lambda _b, _h, _k, event: sent.append(event["event_id"]))
    assert events.flush_event_outbox() == 1 and sent == ["ready"]
    assert [row["event"]["event_id"] for row in events._load_outbox()] == ["future", "exhausted", "later"]
    assert events._load_outbox()[2]["attempts"] == 0


def test_failed_callbacks_consume_budget_without_touching_other_due_records(queue, monkeypatch):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "1")
    for name in ["first", "second", "third"]: enqueue(name)
    post = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(events, "_post_event", post)
    assert events.flush_event_outbox() == 0 and post.call_count == 1
    assert [row["attempts"] for row in events._load_outbox()] == [1, 0, 0]
    assert events.flush_event_outbox() == 0 and post.call_count == 2
    assert [row["attempts"] for row in events._load_outbox()] == [1, 1, 0]


def test_budget_cutoff_preserves_newly_enqueued_and_unselected_records(queue, monkeypatch):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "1")
    enqueue("first"); enqueue("second")
    entered, release = threading.Event(), threading.Event()
    def post(*_):
        entered.set()
        assert release.wait(4)
    monkeypatch.setattr(events, "_post_event", post)
    with ThreadPoolExecutor(1) as pool:
        flushing = pool.submit(events.flush_event_outbox)
        assert entered.wait(4)
        try: enqueue("new")
        finally: release.set()
        assert flushing.result(timeout=4) == 1
    assert [row["event"]["event_id"] for row in events._load_outbox()] == ["second", "new"]


def test_completion_pair_remains_durable_behind_older_backlog(queue, monkeypatch):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "1")
    enqueue("older")
    sent = []
    monkeypatch.setattr(events, "_post_event", lambda _b, _h, _k, event: sent.append(event["event_id"]))
    events.deliver_service_completion_events({}, {"tenant_id": "42", "actor_user_id": "u1",
        "application_id": "app1", "turn_id": "t1"}, "svc-1", "exe-1")
    saved = events._load_outbox()
    assert sent == ["older"] and len(saved) == 2
    original_ids = [row["event"]["event_id"] for row in saved]
    assert events.flush_event_outbox() == 1
    assert events.flush_event_outbox() == 1
    assert sent == ["older", *original_ids] and events._load_outbox() == []


@pytest.mark.parametrize("value", ["0", "-1", "201", "1.5", "bad"])
def test_invalid_batch_configuration_fails_before_delivery(queue, monkeypatch, value):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", value)
    post = Mock()
    monkeypatch.setattr(events, "_post_event", post)
    with pytest.raises(ValueError): events.flush_event_outbox()
    assert not queue.exists()
    post.assert_not_called()


def test_invalid_batch_configuration_rejects_app_startup_before_data_plane(queue, monkeypatch):
    monkeypatch.setenv("DE_FG_EVENT_OUTBOX_BATCH_SIZE", "0")
    init, data = Mock(), Mock()
    monkeypatch.setattr(fg_api.store, "init", init)
    monkeypatch.setattr(fg_api, "ensure_data_plane", data)
    with pytest.raises(ValueError):
        with TestClient(fg_api.app): pass
    init.assert_not_called(); data.assert_not_called()
