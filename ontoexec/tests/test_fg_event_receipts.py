"""R13: only the original event's frozen receipt permits local confirmation."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import httpx
import pytest
from jsonschema import Draft7Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_events as events

SPEC = json.loads((Path(__file__).resolve().parents[2] / "contracts/api/fg-ae-v0.3.json").read_text(encoding="utf-8"))
RECEIPT = Draft7Validator({"$ref": "#/components/schemas/EventReceipt", "components": SPEC["components"]})
EVENT = {"event_id": "original-event"}
INVALID = [None, [], {}, {"event_id": "original-event"},
           {"event_id": "original-event", "receipt_status": "PENDING"},
           {"event_id": "another-event", "receipt_status": "ACCEPTED"},
           {"event_id": "original-event", "receipt_status": True},
           {"event_id": "original-event", "receipt_status": "accepted"},
           {"event_id": "original-event", "receipt_status": "DUPLICATE", "extra": 1}]


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "fixture-token")
    return tmp_path / events.OUTBOX_NAME


def response(body, status=200):
    return httpx.Response(status, json=body, request=httpx.Request("POST", "http://fg.test"))


@pytest.mark.parametrize("body", INVALID)
@pytest.mark.parametrize("kind", ["audit-events", "usage-events"])
def test_invalid_receipt_keeps_original_queued_event_for_retry(queue, monkeypatch, body, kind):
    # A well-formed receipt for another event is still not this event's acknowledgement.
    if isinstance(body, dict):
        assert body.get("event_id") != EVENT["event_id"] or not RECEIPT.is_valid(body)
    events.enqueue_outbox(kind, {}, EVENT)
    original = json.loads(queue.read_text(encoding="utf-8"))
    post = Mock(return_value=response(body))
    monkeypatch.setattr(events.httpx, "post", post)
    assert events.flush_event_outbox() == 0
    saved = json.loads(queue.read_text(encoding="utf-8"))
    assert saved["event"] == EVENT and saved["outbox_id"] == original["outbox_id"]
    assert saved["attempts"] == 1
    assert post.call_args.kwargs["headers"]["Idempotency-Key"] == EVENT["event_id"]


@pytest.mark.parametrize("status,content", [(200, b""), (200, b"not-json"), (204, b""),
                                           (202, b'{"event_id":"original-event","receipt_status":"ACCEPTED"}')])
def test_empty_malformed_or_non_contract_success_does_not_confirm(queue, monkeypatch, status, content):
    events.enqueue_outbox("usage-events", {}, EVENT)
    monkeypatch.setattr(events.httpx, "post", Mock(return_value=httpx.Response(
        status, content=content, request=httpx.Request("POST", "http://fg.test"))))
    assert events.flush_event_outbox() == 0
    assert json.loads(queue.read_text(encoding="utf-8"))["attempts"] == 1


@pytest.mark.parametrize("receipt_status", ["ACCEPTED", "DUPLICATE"])
@pytest.mark.parametrize("kind", ["audit-events", "usage-events"])
def test_original_accepted_or_duplicate_receipt_confirms(queue, monkeypatch, receipt_status, kind):
    receipt = {"event_id": EVENT["event_id"], "receipt_status": receipt_status}
    RECEIPT.validate(receipt)
    events.enqueue_outbox(kind, {}, EVENT)
    monkeypatch.setattr(events.httpx, "post", Mock(return_value=response(receipt)))
    assert events.flush_event_outbox() == 1
    assert queue.read_text(encoding="utf-8") == ""


def test_immediate_bad_receipts_enqueue_original_completion_events(queue, monkeypatch):
    monkeypatch.setattr(events.httpx, "post", Mock(return_value=response({})))
    events.deliver_service_completion_events({}, {"tenant_id": "42", "actor_user_id": "u1",
        "application_id": "app1", "turn_id": "turn-1"}, "replenishment-gap", "execution-1")
    original = [json.loads(line) for line in queue.read_text(encoding="utf-8").splitlines()]
    assert {row["kind"] for row in original} == {"audit-events", "usage-events"}
    for row in original:
        schema = "AuditEvent" if row["kind"] == "audit-events" else "UsageEvent"
        Draft7Validator({"$ref": "#/components/schemas/" + schema,
                         "components": SPEC["components"]}).validate(row["event"])
    calls = []
    def accept(url, **kwargs):
        calls.append(kwargs["headers"]["Idempotency-Key"])
        return response({"event_id": kwargs["json"]["event_id"], "receipt_status": "DUPLICATE"})
    monkeypatch.setattr(events.httpx, "post", accept)
    # The failed initial attempts now use the same durable queue/retry policy.
    for row in original:
        row["next_at"] = 0
    events._save_outbox(original)
    assert events.flush_event_outbox() == 2
    assert calls == [row["event"]["event_id"] for row in original]
    assert queue.read_text(encoding="utf-8") == ""
