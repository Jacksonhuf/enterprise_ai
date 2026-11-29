"""Local operator inspection is filtered, bounded and never mutates/delivers."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_events as events

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "ontoexec/scripts/fg_outbox_inspect.py"


@pytest.fixture
def queue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(events.time, "time", lambda: 100)
    return tmp_path / events.OUTBOX_NAME


def seed():
    records = []
    for event_id, attempts, next_at in [("ready-1", 0, 100), ("wait-1", 2, 101), ("failed-1", 8, 0), ("failed-2", 10, 200)]:
        records.append({"outbox_id": "record-" + event_id, "kind": "usage-events",
            "headers": {"Authorization": "private-token", "X-Delegation-Token": "private-delegation"},
            "event": {"event_id": event_id, "private_field": "private-payload"},
            "attempts": attempts, "next_at": next_at, "private_extra": "private-metadata"})
    records.append({"kind": "audit-events", "headers": {}, "event": {"event_id": "legacy-1"}})
    events._save_outbox(records)


def cli(data_dir, *args):
    return subprocess.run([sys.executable, str(SCRIPT), "--data-dir", str(data_dir), *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=10)


def test_default_inspection_is_safe_metadata_only_and_read_only(queue, monkeypatch):
    seed()
    before = queue.read_bytes()
    save, post, flush = Mock(side_effect=AssertionError("write")), Mock(side_effect=AssertionError("delivery")), Mock(side_effect=AssertionError("flush"))
    monkeypatch.setattr(events, "_save_outbox", save)
    monkeypatch.setattr(events, "_post_event", post)
    monkeypatch.setattr(events, "flush_event_outbox", flush)
    report = events.inspect_event_outbox()
    assert report["summary"] == events.outbox_delivery_snapshot()
    assert report["summary"]["outbox_total"] == 5 and report["summary"]["outbox_exhausted"] == 2
    assert report["matched_count"] == 2 and report["state_filter"] == "EXHAUSTED"
    assert [item["event_id"] for item in report["items"]] == ["failed-1", "failed-2"]
    for item in report["items"]:
        assert set(item) == {"outbox_id", "event_id", "kind", "attempts", "state", "next_at_unix_seconds"}
    assert "private-" not in json.dumps(report) and "headers" not in json.dumps(report)
    assert queue.read_bytes() == before
    save.assert_not_called(); post.assert_not_called(); flush.assert_not_called()


@pytest.mark.parametrize("state,ids", [("ALL", ["ready-1", "wait-1", "failed-1", "failed-2", "legacy-1"]),
    ("READY", ["ready-1", "legacy-1"]), ("WAITING", ["wait-1"]), ("EXHAUSTED", ["failed-1", "failed-2"])])
def test_state_filters_share_health_clock_and_keep_legacy_unchanged(queue, state, ids):
    seed()
    before = queue.read_bytes()
    report = events.inspect_event_outbox(state=state)
    assert [item["event_id"] for item in report["items"]] == ids
    assert report["sampled_at_unix_seconds"] == 100
    legacy = next((item for item in report["items"] if item["event_id"] == "legacy-1"), None)
    if legacy: assert legacy["outbox_id"] is None and legacy["attempts"] == 0
    assert queue.read_bytes() == before


def test_pagination_and_past_end_do_not_hide_global_counts(queue):
    seed()
    first = events.inspect_event_outbox(limit=1)
    second = events.inspect_event_outbox(limit=1, offset=first["next_offset"])
    end = events.inspect_event_outbox(limit=1, offset=10)
    assert first["items"][0]["event_id"] == "failed-1" and first["next_offset"] == 1
    assert second["items"][0]["event_id"] == "failed-2" and second["next_offset"] is None
    assert end["items"] == [] and end["next_offset"] is None
    assert first["summary"] == second["summary"] == end["summary"]
    assert end["matched_count"] == 2


@pytest.mark.parametrize("filters", [{"state": "BAD"}, {"limit": 0}, {"limit": 201},
                                    {"limit": True}, {"offset": -1}, {"offset": True},
                                    {"outcome": "unknown"}])
def test_invalid_filters_are_rejected(queue, filters):
    with pytest.raises(ValueError): events.inspect_event_outbox(**filters)
    assert not queue.exists()


def test_cli_default_json_excludes_saved_secrets_and_preserves_file(queue):
    seed()
    before = queue.read_bytes()
    result = cli(queue.parent)
    assert result.returncode == 0 and result.stderr == ""
    report = json.loads(result.stdout)
    assert [item["event_id"] for item in report["items"]] == ["failed-1", "failed-2"]
    assert report["summary"]["outbox_total"] == 5 and report["matched_count"] == 2
    assert "private-" not in result.stdout
    assert queue.read_bytes() == before


def test_cli_explicit_filter_and_pagination(queue):
    seed()
    result = cli(queue.parent, "--state", "EXHAUSTED", "--limit", "1", "--offset", "1")
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["items"][0]["event_id"] == "failed-2" and report["next_offset"] is None


@pytest.mark.parametrize("kind", ["corrupt", "directory"])
def test_cli_unavailable_input_fails_without_echo_or_mutation(queue, kind):
    if kind == "directory": queue.mkdir()
    else: queue.write_bytes(b'{"Authorization":"private-token"')
    result = cli(queue.parent)
    assert result.returncode == 1 and result.stdout == ""
    assert result.stderr == "Event outbox is unavailable; no records were changed.\n"
    if kind == "directory": assert queue.is_dir()
    else: assert queue.read_bytes() == b'{"Authorization":"private-token"'
    assert "private-" not in result.stderr


@pytest.mark.parametrize("args", [("--limit", "0"), ("--limit", "201"), ("--offset", "-1")])
def test_cli_invalid_bounds_fail_before_reading_queue(queue, args):
    queue.write_bytes(b'private-corrupt-input')
    result = cli(queue.parent, *args)
    assert result.returncode == 2 and result.stdout == "" and "private-" not in result.stderr
    assert queue.read_bytes() == b'private-corrupt-input'


def test_missing_queue_inspection_is_clear_and_does_not_create_it(queue):
    report = events.inspect_event_outbox()
    assert report["summary"]["outbox_delivery_status"] == "CLEAR" and report["items"] == []
    assert not queue.exists()


def test_inspection_projects_only_safe_audit_event_metadata(queue):
    events._save_outbox([
        {
            "outbox_id": "record-audit-partial",
            "kind": "audit-events",
            "headers": {"Authorization": "private-token"},
            "event": {
                "event_id": "audit-partial",
                "event_type": "execution.completed",
                "producer": "D",
                "outcome": "partial",
                "subject": {"actor_user_id": "private-user"},
                "correlation": {"turn_id": "private-turn"},
            },
            "attempts": 2,
            "next_at": 0,
        },
        {
            "outbox_id": "record-usage",
            "kind": "usage-events",
            "headers": {},
            "event": {
                "event_id": "usage-partial",
                "event_type": "private-usage-type",
                "outcome": "private-outcome",
            },
            "attempts": 2,
            "next_at": 0,
        },
    ])

    report = events.inspect_event_outbox(state="ALL")

    audit, usage = report["items"]
    assert audit["event_type"] == "execution.completed"
    assert audit["producer"] == "D"
    assert audit["outcome"] == "partial"
    assert "event_type" not in usage
    assert "producer" not in usage
    assert "outcome" not in usage
    serialized = json.dumps(report)
    assert "private-" not in serialized
    assert "subject" not in serialized and "correlation" not in serialized


def test_outcome_filter_selects_only_matching_audit_events(queue):
    events._save_outbox([
        {
            "outbox_id": "record-audit-success",
            "kind": "audit-events",
            "headers": {},
            "event": {
                "event_id": "audit-success",
                "event_type": "execution.completed",
                "producer": "D",
                "outcome": "success",
            },
            "attempts": 0,
            "next_at": 0,
        },
        {
            "outbox_id": "record-audit-failed",
            "kind": "audit-events",
            "headers": {},
            "event": {
                "event_id": "audit-failed",
                "event_type": "execution.completed",
                "producer": "D",
                "outcome": "failed",
            },
            "attempts": 0,
            "next_at": 0,
        },
        {
            "outbox_id": "record-usage-failed-shape",
            "kind": "usage-events",
            "headers": {},
            "event": {
                "event_id": "usage-failed-shape",
                "outcome": "failed",
            },
            "attempts": 0,
            "next_at": 0,
        },
    ])

    report = events.inspect_event_outbox(state="ALL", outcome="failed")

    assert report["outcome_filter"] == "failed"
    assert report["matched_count"] == 1
    assert [item["event_id"] for item in report["items"]] == ["audit-failed"]
    assert report["items"][0]["outcome"] == "failed"
    assert report["summary"]["outbox_total"] == 3


def test_cli_outcome_filter_uses_same_read_only_view(queue):
    events._save_outbox([
        {
            "outbox_id": "record-audit-partial",
            "kind": "audit-events",
            "headers": {},
            "event": {
                "event_id": "audit-partial",
                "event_type": "execution.completed",
                "producer": "D",
                "outcome": "partial",
            },
            "attempts": 0,
            "next_at": 0,
        },
    ])
    before = queue.read_bytes()

    result = cli(
        queue.parent,
        "--state",
        "ALL",
        "--outcome",
        "partial",
    )

    assert result.returncode == 0 and result.stderr == ""
    report = json.loads(result.stdout)
    assert report["outcome_filter"] == "partial"
    assert [item["event_id"] for item in report["items"]] == ["audit-partial"]
    assert queue.read_bytes() == before


def test_cli_missing_data_directory_is_not_created(queue):
    directory = queue.parent / "missing" / "nested"
    result = cli(directory)
    assert result.returncode == 0 and json.loads(result.stdout)["summary"]["outbox_total"] == 0
    assert not directory.exists()
