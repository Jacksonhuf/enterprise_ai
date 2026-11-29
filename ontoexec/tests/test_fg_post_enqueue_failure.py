"""PR204 review: durable event acknowledgement faults cannot lose business success."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import config, fg_events as events, fg_idempotency as ids, fg_in_flight as journal
from app import fg_service_invoke as service

OWNER = {"tenant_id": "42", "actor_user_id": "u1", "application_id": "app1", "turn_id": "turn1"}
BODY = {"service_ref": {"service_id": "svc-1", "version": "1"}, "arguments": {}}
RESULT = {
    "status": "SUCCESS",
    "data": {"summary": "completed"},
    "steps": [{"step_id": "step-1", "execution_id": "exe-1", "status": "SUCCESS"}],
}


@pytest.fixture
def plane(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ids, "DATA_DIR", tmp_path)
    monkeypatch.setenv("DE_FG_URL", "http://fg.test")
    monkeypatch.setenv("COGNARA_SERVICE_TOKEN", "fixture-token")
    monkeypatch.setenv("DE_FG_VALIDATE_DELAY_MS", "0")
    monkeypatch.setattr(service.e, "catalog", Mock(return_value=[{"service_id": "svc-1", "version": "1", "status": "PUBLISHED"}]))
    monkeypatch.setattr(service.e, "detail", Mock(return_value={}))
    invoke = Mock(return_value=RESULT)
    monkeypatch.setattr(service.e, "invoke", invoke)
    monkeypatch.setattr(events, "_post_event", Mock())
    auth = SimpleNamespace(principal=dict(OWNER), headers={}, check=Mock(), native_principal=lambda: {})
    return tmp_path, auth, invoke


@pytest.mark.parametrize("fault", ["fsync", "replace"])
def test_ack_write_failure_preserves_completed_result_and_same_key_cache(plane, monkeypatch, caplog, fault):
    original = events._save_outbox
    saves = []
    def save(rows):
        saves.append(len(rows))
        if len(saves) == 2:
            with patch.object(events.os, fault, side_effect=OSError("private failure detail")):
                original(rows)
        else:
            original(rows)
    monkeypatch.setattr(events, "_save_outbox", save)
    result = service.execute_service_execution(plane[1], "key-1", BODY)
    assert result["status"] == "SUCCESS" and result["result"] == RESULT["data"]
    assert saves == [2, 0] and journal._load() == {}
    lookup = ids.lookup(ids.owner_key(OWNER), "SERVICE_EXECUTION", "key-1", ids.request_digest(BODY))
    assert lookup["state"] == "COMPLETED" and lookup["service_result"] == result
    saved = events._load_outbox()
    assert len(saved) == 2
    assert service.execute_service_execution(plane[1], "key-1", BODY) == result
    assert plane[2].call_count == 1 and events._load_outbox() == saved
    assert "queued after staging" in caplog.text and "private failure detail" not in caplog.text
    assert events.flush_event_outbox() == 2
    assert events._load_outbox() == []


@pytest.mark.parametrize("fault", ["fsync", "replace"])
def test_first_enqueue_failure_preserves_result_and_pending_marker(plane, monkeypatch, fault):
    original = events._save_outbox
    def fail(rows):
        with patch.object(events.os, fault, side_effect=OSError("disk fault")):
            original(rows)
    monkeypatch.setattr(events, "_save_outbox", fail)
    result = service.execute_service_execution(plane[1], "key-1", BODY)
    assert result["status"] == "SUCCESS" and result["result"] == RESULT["data"]
    assert plane[2].call_count == 1
    assert ids.lookup(
        ids.owner_key(OWNER), "SERVICE_EXECUTION", "key-1", ids.request_digest(BODY)
    )["state"] == "COMPLETED"
    assert journal._load() == {}
    assert events._load_outbox() == []
    events._post_event.assert_not_called()
    assert len(ids.pending_completion_events()) == 1


@pytest.mark.parametrize("error", [OSError("delivery storage fault"), ValueError("bad queue read")])
def test_post_enqueue_delivery_errors_leave_pair_pending(plane, monkeypatch, error):
    monkeypatch.setattr(events, "flush_event_outbox", Mock(side_effect=error))
    result = service.execute_service_execution(plane[1], "key-1", BODY)
    assert result["status"] == "SUCCESS" and journal._load() == {}
    assert len(events._load_outbox()) == 2
    assert service.execute_service_execution(plane[1], "key-1", BODY) == result
    assert plane[2].call_count == 1


def test_completed_cache_and_pending_events_survive_sender_process_restart(tmp_path):
    accepted, receipts = {}, []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            event = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            event_id = event["event_id"]
            status = "DUPLICATE" if event_id in accepted else "ACCEPTED"
            accepted[event_id] = event
            receipts.append(status)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"event_id": event_id, "receipt_status": status}).encode())
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    script = """
import os,pathlib
from types import SimpleNamespace
from unittest.mock import Mock,patch
from app import config,fg_events as ev,fg_service_invoke as s,fg_in_flight as journal
from app.fg_sync_runtime import service_runtime
owner={'tenant_id':'42','actor_user_id':'u1','application_id':'app1','turn_id':'turn1'}
auth=SimpleNamespace(principal=owner,headers={},check=Mock(),native_principal=lambda:{})
body={'service_ref':{'service_id':'svc-1','version':'1'},'arguments':{}}
counter=config.DATA_DIR/'business-count'
def invoke(*args,**kwargs):
    assert not counter.exists(), 'business replayed after completed cache'
    counter.write_text("once", encoding="utf-8")
    return {'status':'SUCCESS','data':{'summary':'completed'},'steps':[{'step_id':'step-1','execution_id':'exe-1','status':'SUCCESS'}]}
s.e.catalog=lambda:[{'service_id':'svc-1','version':'1','status':'PUBLISHED'}]
s.e.detail=lambda *_:{}
s.e.invoke=invoke
original=ev._save_outbox
def save(rows):
    if not rows and os.environ['TEST_ACK_PHASE']=='first':
        with patch.object(ev.os,'replace',side_effect=OSError('ack disk fault')):
            original(rows)
    else: original(rows)
ev._save_outbox=save
with service_runtime():
    result=s.execute_service_execution(auth,'key-1',body)
    assert result['status']=='SUCCESS' and journal._load()=={}
    assert len(ev._load_outbox())==2
    if os.environ['TEST_ACK_PHASE']=='retry':
        assert ev.flush_event_outbox()==2 and ev._load_outbox()==[]
"""
    env = {**os.environ, "DE_DATA_DIR": str(tmp_path), "DE_FG_VALIDATE_DELAY_MS": "0",
           "DE_FG_URL": "http://127.0.0.1:" + str(server.server_port),
           "COGNARA_SERVICE_TOKEN": "fixture-token", "NO_PROXY": "127.0.0.1,localhost"}
    try:
        for phase in ["first", "retry"]:
            subprocess.run([sys.executable, "-c", script], cwd=Path(__file__).resolve().parents[1],
                           env={**env, "TEST_ACK_PHASE": phase}, check=True, timeout=10)
        assert (tmp_path / "business-count").read_text(encoding="utf-8") == "once"
        assert len(accepted) == 2 and receipts == ["ACCEPTED", "ACCEPTED", "DUPLICATE", "DUPLICATE"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
