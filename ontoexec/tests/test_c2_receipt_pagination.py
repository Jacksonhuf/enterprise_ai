"""Governed result completeness follows the C2 receipt, not the requested limit."""
from types import SimpleNamespace

import pytest

from app import d2


@pytest.mark.parametrize(("rows", "has_more", "status"), [
    ([{"subject": "urn:test:1"}], False, "SUCCESS"),
    ([{"subject": "urn:test:1"}], True, "PARTIAL"),
    ([], False, "EMPTY"),
])
def test_governed_pagination(monkeypatch, rows, has_more, status):
    receipt = {"config": {"revision": 1}, "has_more": has_more}
    monkeypatch.setattr(d2.resolver, "c2", lambda: SimpleNamespace(
        adapter_id="c2-http",
        execute=lambda *_: {"rows": rows, "row_count": len(rows),
                            "columns": ["subject"], "c2": receipt},
    ))
    out = d2.dispatch({"limit": 1, "envelope": {"task_id": "test", "capability_type": "RELATIONAL_SEMANTIC_QUERY"}})
    assert out["status"] == status
    assert out["c2"] == receipt
    assert out["degraded"] is has_more
