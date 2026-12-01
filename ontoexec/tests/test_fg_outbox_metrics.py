"""R13/R21: exhausted or unreadable queues cannot be reported as delivered."""
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_api, fg_events as events

SMOKE_PATH = Path(__file__).resolve().parents[1] / "scripts/fg_de_smoke.py"
spec = importlib.util.spec_from_file_location("fg_outbox_metrics_smoke", SMOKE_PATH)
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "test-token")
    monkeypatch.setattr(events.time, "time", lambda: 100)
    return tmp_path / events.OUTBOX_NAME


def row(attempts=0, next_at=0):
    return {"kind": "usage-events", "headers": {"Authorization": "private-token"},
            "event": {"event_id": "private-event", "private_field": "private-payload"},
            "attempts": attempts, "next_at": next_at}


def audit_row(outcome, attempts=0, next_at=0, event_id=None):
    return {
        "kind": "audit-events",
        "headers": {},
        "event": {
            "event_id": event_id or f"audit-{outcome}",
            "event_type": "execution.completed",
            "producer": "D",
            "outcome": outcome,
        },
        "attempts": attempts,
        "next_at": next_at,
    }


def ready_health(snapshot, async_status="DISABLED"):
    return {
        **snapshot,
        "status": "UP",
        "async_task_store_status": async_status,
        "completion_cache_status": "AVAILABLE",
        "completion_event_recovery_pending": 0,
        "sync_journal_store_status": "AVAILABLE",
        "cancel_request_store_status": "AVAILABLE",
        "cancel_intent_store_status": "AVAILABLE",
        "context_receipt_store_status": "AVAILABLE",
        "abort_signal_store_status": "AVAILABLE",
        "platform_database_status": "AVAILABLE",
        "fg_downstream": "rules-only",
        "scenario_database_status": "NOT_REQUIRED",
    }


def test_missing_queue_is_clear_without_creating_file(queue):
    snapshot = events.outbox_delivery_snapshot()
    assert snapshot == {"outbox_total": 0, "outbox_pending": 0, "outbox_retry_ready": 0,
                        "outbox_retry_waiting": 0, "outbox_exhausted": 0,
                        "outbox_oldest_pending_age_seconds": 0, "outbox_pending_age_unknown": 0,
                        "outbox_pending_audit_outcomes": {
                            "success": 0, "accepted": 0, "denied": 0,
                            "failed": 0, "partial": 0, "canceled": 0,
                        },
                        "outbox_exhausted_audit_outcomes": {
                            "success": 0, "accepted": 0, "denied": 0,
                            "failed": 0, "partial": 0, "canceled": 0,
                        },
                        "outbox_delivery_status": "CLEAR"}
    assert not queue.exists()
    smoke._assert_outbox_drained(ready_health(snapshot))


@pytest.mark.parametrize("saved,expected", [
    ([row(0, 100)], (1, 1, 1, 0, 0, "PENDING")),
    ([row(0, 100.01)], (1, 1, 0, 1, 0, "PENDING")),
    ([row(8), row(12)], (2, 0, 0, 0, 2, "EXHAUSTED")),
    ([row(7, 100), row(0, 101), row(8)], (3, 2, 1, 1, 1, "EXHAUSTED")),
])
def test_snapshot_partitions_records_without_modifying_legacy_queue(queue, saved, expected):
    events._save_outbox(saved)
    before = queue.read_bytes()
    snapshot = events.outbox_delivery_snapshot()
    keys = ("outbox_total", "outbox_pending", "outbox_retry_ready", "outbox_retry_waiting", "outbox_exhausted", "outbox_delivery_status")
    assert tuple(snapshot[key] for key in keys) == expected
    assert events.outbox_pending_count() == expected[1]
    assert snapshot["outbox_total"] == snapshot["outbox_pending"] + snapshot["outbox_exhausted"]
    assert snapshot["outbox_pending"] == snapshot["outbox_retry_ready"] + snapshot["outbox_retry_waiting"]
    assert queue.read_bytes() == before
    with pytest.raises(RuntimeError): smoke._assert_outbox_drained(snapshot)


def test_retry_exhaustion_is_visible_and_does_not_trigger_extra_delivery(queue, monkeypatch):
    events.enqueue_outbox("usage-events", {}, {"event_id": "retry-event"})
    post = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(events, "_post_event", post)
    for attempt in range(8):
        monkeypatch.setattr(events.time, "time", lambda n=attempt: 100 + n * 100)
        assert events.flush_event_outbox() == 0
    snapshot = events.outbox_delivery_snapshot()
    assert snapshot["outbox_pending"] == 0 and snapshot["outbox_exhausted"] == 1
    assert snapshot["outbox_total"] == 1 and snapshot["outbox_delivery_status"] == "EXHAUSTED"
    before = queue.read_bytes()
    assert events.flush_event_outbox() == 0 and post.call_count == 8
    assert queue.read_bytes() == before


def test_health_partitions_audit_outcomes_without_counting_usage(queue):
    events._save_outbox([
        audit_row("partial", event_id="audit-partial-ready"),
        audit_row("failed", attempts=8, event_id="audit-failed-exhausted"),
        audit_row("success", next_at=101, event_id="audit-success-waiting"),
        row(0, 100),
    ])

    health = TestClient(fg_api.app).get("/healthz").json()

    assert health["outbox_pending_audit_outcomes"] == {
        "success": 1,
        "accepted": 0,
        "denied": 0,
        "failed": 0,
        "partial": 1,
        "canceled": 0,
    }
    assert health["outbox_exhausted_audit_outcomes"] == {
        "success": 0,
        "accepted": 0,
        "denied": 0,
        "failed": 1,
        "partial": 0,
        "canceled": 0,
    }
    assert health["outbox_pending"] == 3
    assert health["outbox_exhausted"] == 1
    assert health["outbox_total"] == 4
    assert "private-" not in TestClient(fg_api.app).get("/healthz").text


def test_health_prometheus_exposes_fixed_backlog_gauges(queue):
    events._save_outbox([
        audit_row("partial", event_id="audit-partial-ready"),
        audit_row("failed", attempts=8, event_id="audit-failed-exhausted"),
        row(0, 100),
    ])

    response = TestClient(fg_api.app).get("/healthz?format=prometheus")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "text/plain; version=0.0.4"
    )
    text = response.text
    assert 'cognara_de_outbox_audit_pending{outcome="partial"} 1' in text
    assert 'cognara_de_outbox_audit_exhausted{outcome="failed"} 1' in text
    assert 'cognara_de_outbox_audit_pending{outcome="canceled"} 0' in text
    assert "cognara_de_outbox_pending 2" in text
    assert "cognara_de_outbox_exhausted 1" in text
    assert 'cognara_de_store_up{store="completion_event_recovery"}' in text
    assert "private-" not in text


def test_unreadable_health_prometheus_is_503_without_private_details(
    queue, monkeypatch,
):
    monkeypatch.setattr(
        events,
        "_load_outbox",
        Mock(side_effect=PermissionError("private-directory")),
    )

    response = TestClient(fg_api.app).get("/healthz?format=prometheus")

    assert response.status_code == 503
    assert "cognara_de_health_up 0" in response.text
    assert "cognara_de_outbox_oldest_pending_age_seconds" not in response.text
    assert "private-directory" not in response.text


def test_pending_age_includes_waiting_but_excludes_exhausted(queue):
    ready = row(next_at=100)
    ready["event"]["occurred_at"] = "1970-01-01T00:01:20Z"
    waiting = audit_row("success", next_at=120)
    waiting["event"]["occurred_at"] = "1970-01-01T08:00:30+08:00"
    exhausted = audit_row("failed", attempts=8)
    exhausted["event"]["occurred_at"] = "1970-01-01T00:00:01Z"
    events._save_outbox([ready, waiting, exhausted])

    client = TestClient(fg_api.app)
    health = client.get("/healthz").json()
    assert health["outbox_oldest_pending_age_seconds"] == 70
    assert health["outbox_pending_age_unknown"] == 0
    assert events.inspect_event_outbox()["summary"]["outbox_oldest_pending_age_seconds"] == 70
    metrics = client.get("/healthz?format=prometheus").text
    assert "cognara_de_outbox_oldest_pending_age_seconds 70\n" in metrics
    assert "cognara_de_outbox_pending_age_unknown 0\n" in metrics


@pytest.mark.parametrize("occurred_at", [None, "invalid", "1970-01-01T00:00:01", "1970-01-01T00:02:00Z"])
def test_pending_age_is_unknown_when_a_pending_timestamp_is_unusable(queue, occurred_at):
    legacy = row()
    if occurred_at is not None:
        legacy["event"]["occurred_at"] = occurred_at
    known = audit_row("success")
    known["event"]["occurred_at"] = "1970-01-01T00:00:01Z"
    events._save_outbox([legacy, known])

    client = TestClient(fg_api.app)
    health = client.get("/healthz").json()
    assert health["outbox_pending"] == 2
    assert health["outbox_oldest_pending_age_seconds"] is None
    assert health["outbox_pending_age_unknown"] == 1
    metrics = client.get("/healthz?format=prometheus").text
    assert "cognara_de_outbox_oldest_pending_age_seconds" not in metrics
    assert "cognara_de_outbox_pending_age_unknown 1\n" in metrics


def test_health_reports_exhausted_counts_without_payload_or_callbacks(queue, monkeypatch):
    events._save_outbox([row(8)])
    post = Mock(side_effect=AssertionError("health must not send callbacks"))
    monkeypatch.setattr(events, "_post_event", post)
    before = queue.read_bytes()
    response = TestClient(fg_api.app).get("/healthz")
    assert response.status_code == 200
    health = response.json()
    assert health["status"] == "UP"  # Process liveness is separate from event delivery.
    assert health["outbox_pending"] == 0 and health["outbox_exhausted"] == 1
    assert health["outbox_total"] == 1 and health["outbox_delivery_status"] == "EXHAUSTED"
    assert "private-" not in response.text
    assert queue.read_bytes() == before
    post.assert_not_called()
    with pytest.raises(RuntimeError): smoke._assert_outbox_drained(health)


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "DEGRADED"),
        ("async_task_store_status", "UNAVAILABLE"),
        ("completion_cache_status", "UNAVAILABLE"),
        ("sync_journal_store_status", "UNAVAILABLE"),
        ("cancel_request_store_status", "UNAVAILABLE"),
        ("cancel_intent_store_status", "UNAVAILABLE"),
        ("abort_signal_store_status", "UNAVAILABLE"),
    ],
)
def test_smoke_rejects_degraded_or_unavailable_critical_stores(field, value):
    snapshot = {
        "outbox_total": 0,
        "outbox_pending": 0,
        "outbox_retry_ready": 0,
        "outbox_retry_waiting": 0,
        "outbox_exhausted": 0,
        "outbox_delivery_status": "CLEAR",
    }
    health = ready_health(snapshot)
    health[field] = value
    with pytest.raises(RuntimeError):
        smoke._assert_outbox_drained(health)


@pytest.mark.parametrize("raw", [b'{"headers":{"Authorization":"private-token"', b'[]\n'])
def test_unreadable_queue_health_is_unavailable_not_zero(queue, raw):
    queue.write_bytes(raw)
    response = TestClient(fg_api.app).get("/healthz")
    assert response.status_code == 503
    assert response.json() == {"status": "DEGRADED", "outbox_delivery_status": "UNAVAILABLE"}
    assert "outbox_pending" not in response.json() and "private-" not in response.text
    assert queue.read_bytes() == raw
    with pytest.raises(RuntimeError): smoke._assert_outbox_drained(response.json())


def test_queue_io_error_has_no_sensitive_details(queue, monkeypatch):
    monkeypatch.setattr(events, "_load_outbox", Mock(side_effect=PermissionError("private-directory")))
    response = TestClient(fg_api.app).get("/healthz")
    assert response.status_code == 503 and "private-directory" not in response.text
    assert response.json()["outbox_delivery_status"] == "UNAVAILABLE"


@pytest.mark.parametrize("health", [None, [], {}, {"outbox_pending": 0},
    {"outbox_total": 1, "outbox_pending": 0, "outbox_retry_ready": 0, "outbox_retry_waiting": 0,
     "outbox_exhausted": 1, "outbox_delivery_status": "EXHAUSTED"},
    {"outbox_total": False, "outbox_pending": 0, "outbox_retry_ready": 0, "outbox_retry_waiting": 0,
     "outbox_exhausted": 0, "outbox_delivery_status": "CLEAR"},
    {"outbox_total": 0, "outbox_pending": 0, "outbox_retry_ready": 0, "outbox_retry_waiting": 0,
     "outbox_exhausted": "0", "outbox_delivery_status": "CLEAR"},
])
def test_smoke_rejects_missing_exhausted_or_invalid_snapshot(health):
    with pytest.raises(RuntimeError): smoke._assert_outbox_drained(health)
