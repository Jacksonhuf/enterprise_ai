from copy import deepcopy
from pathlib import Path

import pytest

from build_remote_order_trial_scope import build


RAW = {"config": {"revision": 1}, "audit_file": "/var/tmp/old-audit", "scope": {
    "tenant_id": "t", "users": ["t/admin", "t/other"], "applications": ["t/app", "t/other"],
    "subject_iris": ["urn:orders:1", "urn:orders:2"], "queries": [{"ignored": True}],
}}


def options(tmp_path):
    return dict(user="t/admin", application="t/app", subject="urn:orders:1", audit_file=tmp_path / "trial.ndjson")


def test_no_global_scope_or_input_mutation(tmp_path):
    source = deepcopy(RAW)
    result = build(source, **options(tmp_path))
    assert source == RAW and result["config"] == RAW["config"]
    assert result["scope"] == {"tenant_id": "t", "users": ["t/admin"], "applications": ["t/app"],
                               "subject_iris": ["urn:orders:1"], "queries": [], "application_queries": {
                                   "t/app": [{"object_item": "customer-order", "operation": "LIST",
                                              "field_item": "customer-order.quantity", "subjects": ["urn:orders:1"]}]}}


@pytest.mark.parametrize("bad", [{"user": "other/admin"}, {"application": "t/new"}, {"subject": "urn:orders:3"},
                                 {"audit_file": Path("/var/tmp/old-audit")}, {"audit_file": Path("relative")}])
def test_refuses_boundary_widening_or_shared_audit(tmp_path, bad):
    with pytest.raises(ValueError):
        build(RAW, **(options(tmp_path) | bad))
