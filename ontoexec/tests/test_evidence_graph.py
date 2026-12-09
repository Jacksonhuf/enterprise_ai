"""#408: trusted evidence graph projection contract."""
from types import SimpleNamespace

from app import fg_api, graph_export, store


class _Auth:
    principal = {"actor_user_id": "u1", "tenant_id": "3", "application_id": "app1"}

    def check(self, kind, resource_id, action):
        assert (kind, resource_id, action) == ("EXECUTION", "exe_1", "evidence.read")
        return {"decision": "ALLOW"}


def test_evidence_graph_is_wrapped_and_read_only(monkeypatch):
    monkeypatch.setattr(fg_api, "FGAuthorization", lambda request: _Auth())
    monkeypatch.setattr(
        fg_api, "evidence_response",
        lambda execution_id, principal: {"execution_id": execution_id, "status": "SUCCESS"},
    )
    monkeypatch.setattr(
        fg_api.store, "get_evidence_by_execution",
        lambda execution_id: {"evidence_id": "evd_1", "task_id": "tsk_1"},
    )
    monkeypatch.setattr(
        graph_export, "export",
        lambda ids: {"nodes": [{"id": "asset:1"}], "edges": [], "refs": [{"evidence_id": ids[0]}]},
    )
    request = SimpleNamespace(headers={"x-request-id": "req_evidence_graph_1"})
    out = fg_api._execution_evidence_graph_request(request, "exe_1")
    assert out["contract_revision"] == "de.evidence-graph.v1"
    assert out["execution_id"] == "exe_1"
    assert out["read_only"] is True
    assert out["evidence_refs"][0]["evidence_id"] == "evd_1"
    assert out["graph"]["nodes"][0]["id"] == "asset:1"


def test_evidence_graph_rejects_missing_evidence(monkeypatch):
    monkeypatch.setattr(fg_api, "FGAuthorization", lambda request: _Auth())
    monkeypatch.setattr(fg_api.store, "get_evidence_by_execution", lambda execution_id: None)
    request = SimpleNamespace(headers={"x-request-id": "req_evidence_graph_2"})
    try:
        fg_api._execution_evidence_graph_request(request, "exe_1")
    except Exception as exc:
        assert getattr(exc, "code", "") == "ASSET_UNAVAILABLE"
    else:
        raise AssertionError("missing evidence must fail closed")


def test_evidence_graph_tenant_is_fail_closed():
    from app.fg_support import _principal_matches

    owner = {"user_id": "u1", "tenant_id": "3", "application_id": "app1"}
    same = {"actor_user_id": "u1", "tenant_id": "3", "application_id": "app1"}
    other = {"actor_user_id": "u1", "tenant_id": "4", "application_id": "app1"}
    missing = {"actor_user_id": "u1", "application_id": "app1"}
    assert _principal_matches({"principal_context": owner}, same) is True
    assert _principal_matches({"principal_context": owner}, other) is False
    assert _principal_matches({"principal_context": owner}, missing) is False
    assert _principal_matches({"principal_context": {"user_id": "u1", "application_id": "app1"}}, same) is False
