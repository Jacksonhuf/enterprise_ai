import json

from app.business_evidence_contract import business_evidence


def test_business_steps_come_from_published_descriptor(tmp_path, monkeypatch):
    descriptor = {
        "rules": {
            "rule.test": {
                "rule_summary": "按新的业务口径计算。",
                "limits": ["仅用于本次测试"],
                "steps": [
                    {"business_step": "核对资料", "what": "读取订单", "why": "确认对象",
                     "result_template": "订单 {order}，可用成品 {finished} 件。", "data_sources": True},
                    {"business_step": "应用规则", "what": "计算", "why": "得出结果",
                     "result_template": "{rule_summary}共 {material_count} 种物料。"},
                ],
            }
        }
    }
    path = tmp_path / "descriptors.json"
    path.write_text(json.dumps(descriptor, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("DE_BUSINESS_DESCRIPTORS", str(path))
    result = business_evidence(
        execution_id="exe_1", status="SUCCESS",
        rules=[{"id": "rule.test", "inputs": {"order_id": "SO1002"},
                "detail": {"columns": [{"name": "物料"}, {"name": "缺口"}], "rows": [["芯片", "276.6"]],
                           "calculation_inputs": {"finished_available": "20.0000"}}}],
        source_reference={"package": "订单与库存"}, result_digest="sha256:x",
    )
    assert [step["business_step"] for step in result["flow"]] == ["核对资料", "应用规则"]
    assert result["flow"][0]["result"] == "订单 SO1002，可用成品 20.0000 件。"
    assert result["flow"][1]["result"] == "按新的业务口径计算。共 1 种物料。"
    assert result["basis"]["limits"][0] == "仅用于本次测试"


def test_unknown_rule_does_not_invent_a_flow(tmp_path, monkeypatch):
    path = tmp_path / "descriptors.json"
    path.write_text('{"rules": {}}', encoding="utf-8")
    monkeypatch.setenv("DE_BUSINESS_DESCRIPTORS", str(path))
    result = business_evidence(
        execution_id="exe_1", status="SUCCESS", rules=[{"id": "rule.unknown", "detail": {
            "columns": [{"name": "private"}], "rows": [["internal-only"]],
        }}],
        source_reference={}, result_digest="sha256:x",
    )
    assert result["flow"] == []
    assert result["answer"] is None


def test_failed_execution_does_not_project_a_saved_table():
    result = business_evidence(
        execution_id="exe_1", status="FAILED", rules=[{"id": "rule.fg.so1002_replenishment", "detail": {
            "columns": [{"name": "物料"}], "rows": [["芯片"]],
        }}],
        source_reference={}, result_digest="sha256:x",
    )
    assert result["flow"] == []
    assert result["answer"] is None
