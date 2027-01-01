import json
from app import fg_api


def test_only_matching_durable_denial_can_settle(monkeypatch):
    env={"task_id":"task"}
    outcome=dict(task_id="task",execution_id="e",status="FAILED",error={"code":"AUTHORIZATION_DENIED"})
    row=dict(status="FAILED",execution_id="e",envelope=json.dumps(env),result=json.dumps(outcome))
    monkeypatch.setattr(fg_api.store,"get_task",lambda _:row)
    monkeypatch.setattr(fg_api.store,"get_evidence_by_execution",lambda _:None)
    assert not fg_api._recorded_denial(env,outcome,403)
    monkeypatch.setattr(fg_api.store,"get_evidence_by_execution",lambda _:{"execution_id":"e"})
    assert fg_api._recorded_denial(env,outcome,403)
    assert not fg_api._recorded_denial(env,outcome,500)
    assert not fg_api._recorded_denial(env,dict(outcome,execution_id="other"),403)
    assert not fg_api._recorded_denial(dict(env,target="changed"),outcome,403)
    row["status"]="SUCCESS"
    assert not fg_api._recorded_denial(env,outcome,403)
