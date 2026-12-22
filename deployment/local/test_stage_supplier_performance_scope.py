from copy import deepcopy

import pytest

from stage_supplier_performance_scope import MAPPING, stage


APP = "app_" + "a" * 24


def manifest():
    return {"mapping_id": MAPPING, "config": {"key": {"mapping_id": MAPPING}}, "scope": {
        "tenant_id": "42", "users": ["42/demo-user"], "applications": [f"42/{APP}"],
        "subject_iris": ["urn:abc-val:supplier/S1", "urn:abc-val:supplier-delivery-kpi/S1"],
    }}


def test_scopes_have_distinct_subjects_and_bounded_relationship_targets():
    src = manifest()
    orig = deepcopy(src)
    result = stage(src, APP, ["S1"])
    assert src == orig
    selectors = result["scope"]["application_queries"][f"42/{APP}"]
    assert len(selectors) == 4
    assert selectors[2]["objects"] == selectors[3]["subjects"] == ["urn:abc-val:supplier-delivery-kpi/S1"]
    with pytest.raises(ValueError, match="replace"):
        stage(result, APP, ["S1"])


@pytest.mark.parametrize("keys", [[], ["S2"], ["S1", "S1"], ["../S1"]])
def test_does_not_discover_scope_from_source(keys):
    with pytest.raises(ValueError):
        stage(manifest(), APP, keys)


def test_supplier_authorization_does_not_grant_its_kpi():
    src = manifest()
    src["scope"]["subject_iris"].pop()
    with pytest.raises(ValueError, match="both"):
        stage(src, APP, ["S1"])
