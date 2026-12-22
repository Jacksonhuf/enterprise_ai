from copy import deepcopy

import pytest

from stage_commitment_history_scope import MAPPING, stage


APP = "app_" + "a" * 24


def manifest():
    return {"mapping_id": MAPPING, "config": {"key": {"mapping_id": MAPPING}}, "scope": {
        "tenant_id": "42", "users": ["42/demo-user"], "applications": [f"42/{APP}"],
        "subject_iris": ["urn:abc-val:atp-commitment/H1"], "reviewed_order_iris": ["urn:abc-val:customer-order/O1"],
    }}


def test_order_can_be_a_bounded_edge_target_but_not_a_query_root():
    src = manifest()
    before = deepcopy(src)
    out = stage(src, APP, [("H1", "O1")])
    assert src == before
    selectors = out["scope"]["application_queries"][f"42/{APP}"]
    assert len(selectors) == 7 and all(row["object_item"] == "atp-commitment" for row in selectors)
    assert selectors[-1]["objects"] == ["urn:abc-val:customer-order/O1"]
    with pytest.raises(ValueError, match="must not be replaced"):
        stage(out, APP, [("H1", "O1")])


@pytest.mark.parametrize("pairs", [[], [("H1", "O2")], [("H2", "O1")], [("H1", "O1"), ("H1", "O1")]])
def test_unreviewed_or_ambiguous_subjects_and_targets_are_rejected(pairs):
    with pytest.raises(ValueError):
        stage(manifest(), APP, pairs)
