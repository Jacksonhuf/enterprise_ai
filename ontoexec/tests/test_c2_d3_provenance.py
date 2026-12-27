import pytest

from app import d3
from app.replenishment_service import GOVERNED_RULE_REF, NETTED_RULE_REF


@pytest.mark.parametrize("receipt_kind,expected", [
    ("exact", "GOVERNED_C2"), ("missing", "C2_FACTS_NOT_VERIFIED"),
    ("wrong-config", "C2_FACTS_NOT_VERIFIED"),
])
def test_formal_relational_receipt_preserves_provenance(monkeypatch, receipt_kind, expected):
    saved = []
    monkeypatch.setattr(d3.store, "save_evidence", lambda _eid, _execution, body, _when: saved.append(body))
    config = {"key": {"asset_id": "a" * 32, "mapping_id": "test"}, "revision": 1, "digest": "b" * 64}
    resolved = {"envelope": {"capability_type": "RELATIONAL_SEMANTIC_QUERY"}, "asset_kind": "B1",
                "asset": {"id": "a" * 32, "version": "1", "from_a4": True, "config_ref": config}}
    receipt = {"call_id": "query-1", "scope_ref": "scope-1", "mapping_revision": 1,
               "config": config if receipt_kind == "exact" else dict(config, revision=2),
               "page": {"has_more": False}, "reads": [{"call_id": "read-1"}]}
    if receipt_kind == "missing":
        receipt = None
    d3.record(resolved, {"c2": receipt, "data": {"rows": []}}, "task-1")
    assert saved[0]["upstream"]["source"] == expected
    assert saved[0]["c2"] == receipt
    assert "create-database.sql" not in str(saved[0]["upstream"])


@pytest.mark.parametrize("rule_ref", [GOVERNED_RULE_REF, NETTED_RULE_REF])
def test_unverified_planning_facts_do_not_fall_back_to_demo_provenance(rule_ref):
    assert d3._upstream_block({"payload": {"rule_ref": rule_ref}}, {}) == {"source": "C2_FACTS_NOT_VERIFIED"}
