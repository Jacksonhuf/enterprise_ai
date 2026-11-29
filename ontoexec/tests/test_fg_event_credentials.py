"""FGX-10/12 use current ServiceAuth; queue files must not pin request credentials."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_events as events

OLD = {"Authorization": "Bearer revoked-token", "X-Delegation-Token": "legacy-delegation", "Extra": "private-extra"}
EVENT = {"event_id": "stable-event"}


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "current-token")
    return tmp_path / events.OUTBOX_NAME


def legacy(queue):
    row = {"outbox_id": "stable-record", "kind": "usage-events", "headers": dict(OLD),
           "event": dict(EVENT), "attempts": 0, "next_at": 0}
    queue.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return row


def response(event, status=200):
    return httpx.Response(status, json={"event_id": event["event_id"], "receipt_status": "ACCEPTED"},
                          request=httpx.Request("POST", "http://fg.test"))


def test_new_records_do_not_persist_request_credentials(queue):
    events.enqueue_outbox("usage-events", OLD, EVENT)
    row = events._load_outbox()[0]
    assert row["headers"] == {} and row["event"] == EVENT
    raw = queue.read_text(encoding="utf-8")
    assert all(value not in raw for value in OLD.values())


def test_completion_pair_uses_current_service_only(queue, monkeypatch):
    sent = []
    def post(_url, **kwargs):
        sent.append(kwargs["headers"])
        assert len(events._load_outbox()) == 2
        assert all(row["headers"] == {} for row in events._load_outbox())
        return response(kwargs["json"])
    monkeypatch.setattr(events.httpx, "post", post)
    events.deliver_service_completion_events(OLD, {"tenant_id": "42", "actor_user_id": "u1",
        "application_id": "app1", "turn_id": "turn1"}, "svc-1", "exe-1")
    assert len(sent) == 2
    assert all(headers["Authorization"] == "Bearer current-token" and "X-Delegation-Token" not in headers for headers in sent)
    assert events._load_outbox() == []


@pytest.mark.parametrize("kind", ["audit-events", "usage-events"])
def test_post_reads_current_configuration_for_every_attempt(queue, monkeypatch, kind):
    post = Mock(return_value=response(EVENT))
    monkeypatch.setattr(events.httpx, "post", post)
    events._post_event("http://fg.test", OLD, kind, EVENT)
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "rotated-token")
    events._post_event("http://fg.test", OLD, kind, EVENT)
    sent = [call.kwargs for call in post.call_args_list]
    assert [call["headers"]["Authorization"] for call in sent] == ["Bearer current-token", "Bearer rotated-token"]
    assert all(
        set(call["headers"]) == {
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
        }
        and call["headers"]["X-Request-ID"].startswith("event_")
        for call in sent
    )
    assert all(call["json"] == EVENT and call["headers"]["Idempotency-Key"] == EVENT["event_id"] for call in sent)


def test_legacy_credentials_removed_before_callback_even_when_delivery_fails(queue, monkeypatch):
    old = legacy(queue)
    def post(_url, **kwargs):
        assert events._load_outbox()[0]["headers"] == {}
        assert kwargs["headers"]["Authorization"] == "Bearer current-token"
        assert "X-Delegation-Token" not in kwargs["headers"]
        return response(EVENT, 401)
    monkeypatch.setattr(events.httpx, "post", post)
    assert events.flush_event_outbox(OLD) == 0
    row = events._load_outbox()[0]
    assert row["headers"] == {} and row["event"] == old["event"] and row["outbox_id"] == old["outbox_id"]
    assert row["attempts"] == 1 and all(value not in queue.read_text(encoding="utf-8") for value in OLD.values())


def test_enqueue_cleans_existing_headers_in_same_atomic_write(queue):
    old = legacy(queue)
    events.enqueue_outbox("usage-events", OLD, {"event_id": "second-event"})
    rows = events._load_outbox()
    assert all(row["headers"] == {} for row in rows)
    assert rows[0]["event"] == old["event"] and rows[0]["attempts"] == 0
    assert rows[0]["outbox_id"] == "stable-record"


@pytest.mark.parametrize("fault", ["fsync", "replace"])
def test_migration_write_failure_keeps_original_and_does_not_send(queue, monkeypatch, fault):
    legacy(queue)
    before = queue.read_bytes()
    post = Mock()
    monkeypatch.setattr(events.httpx, "post", post)
    monkeypatch.setattr(events.os, fault, Mock(side_effect=OSError("disk fault")))
    with pytest.raises(OSError): events.flush_event_outbox()
    assert queue.read_bytes() == before
    post.assert_not_called()


@pytest.mark.parametrize("setting", ["DE_FG_URL", "COGNARA_SERVICE_TOKEN"])
def test_missing_configuration_cannot_fall_back_to_saved_credentials(queue, monkeypatch, setting):
    legacy(queue)
    before = queue.read_bytes()
    monkeypatch.setenv(setting, "")
    post = Mock()
    monkeypatch.setattr(events.httpx, "post", post)
    assert events.flush_event_outbox(OLD) == 0 and queue.read_bytes() == before
    post.assert_not_called()


def test_direct_post_rejects_missing_current_credential(queue, monkeypatch):
    monkeypatch.delenv("COGNARA_SERVICE_TOKEN")
    post = Mock()
    monkeypatch.setattr(events.httpx, "post", post)
    with pytest.raises(ValueError): events._post_event("http://fg.test", OLD, "usage-events", EVENT)
    post.assert_not_called()


def test_current_credential_not_sent_to_unknown_event_kind(queue, monkeypatch):
    post = Mock()
    monkeypatch.setattr(events.httpx, "post", post)
    with pytest.raises(ValueError): events._post_event("http://fg.test", OLD, "identity/introspect", EVENT)
    post.assert_not_called()


def test_read_only_views_do_not_migrate_legacy_credentials(queue):
    legacy(queue)
    before = queue.read_bytes()
    assert events.outbox_delivery_snapshot()["outbox_total"] == 1
    report = events.inspect_event_outbox(state="ALL")
    assert report["items"][0]["event_id"] == EVENT["event_id"]
    assert queue.read_bytes() == before and all(value not in json.dumps(report) for value in OLD.values())
