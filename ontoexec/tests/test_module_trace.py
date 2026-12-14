import json

from app.module_trace import record, trace_scope


def test_module_trace_records_redacted_input_and_output(tmp_path, monkeypatch):
    path = tmp_path / "trace.jsonl"
    monkeypatch.setenv("DE_MODULE_TRACE_LOG", str(path))
    record(
        "D/E", "service_invoke",
        input={"service_id": "replenishment-gap", "arguments": {"order_id": "SO1002"},
               "token": "must-not-appear", "headers": {"Authorization": "Bearer secret"}},
        output={"status": "SUCCESS", "rows": 4},
        result="SUCCESS", execution_id="exe_1", call_id="call_1", duration_ms=12,
    )
    entry = json.loads(path.read_text(encoding="utf-8"))
    assert entry["module"] == "D/E"
    assert entry["result"] == "SUCCESS"
    assert entry["execution_id"] == "exe_1"
    assert entry["input"]["arguments"] == {"order_id": "SO1002"}
    assert entry["input"]["token"] == "[redacted]"
    assert "must-not-appear" not in path.read_text(encoding="utf-8")
    assert "Bearer secret" not in path.read_text(encoding="utf-8")
    assert entry["output"] == {"status": "SUCCESS", "rows": 4}


def test_module_trace_can_be_disabled(tmp_path, monkeypatch):
    path = tmp_path / "trace.jsonl"
    monkeypatch.setenv("DE_MODULE_TRACE_LOG", str(path))
    monkeypatch.setenv("DE_MODULE_TRACE", "0")
    record("A4", "asset_context", input={"asset_id": "a"}, result="OK")
    assert not path.exists()


def test_module_trace_links_modules_to_the_same_task_trace(tmp_path, monkeypatch):
    path = tmp_path / "trace.jsonl"
    monkeypatch.setenv("DE_MODULE_TRACE_LOG", str(path))
    with trace_scope("tsk_service_1"):
        record("A4", "asset_context", input={"asset_id": "a"}, result="OK")
        record("C2", "semantic_query", input={"query": {"object_item": "customer-order"}}, result="OK")
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [line["module"] for line in lines] == ["A4", "C2"]
    assert {line["trace_id"] for line in lines} == {"tsk_service_1"}
