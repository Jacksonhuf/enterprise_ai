from copy import deepcopy

import pytest

from stage_inbound_query_scope import MAPPING, stage


APP = "app_" + "a" * 24
OTHER = "app_" + "b" * 24


def manifest():
    return {"mapping_id": MAPPING, "config": {"key": {"mapping_id": MAPPING}}, "scope": {
        "tenant_id": "42", "users": ["42/demo"], "applications": ["42/" + APP, "42/" + OTHER],
        "subject_iris": ["urn:abc-val:inbound/R2", "urn:abc-val:inbound/R1"],
        "queries": [], "application_queries": {"42/" + OTHER: []},
    }}


def test_stage_is_exact_and_leaves_original_unchanged():
    current = manifest()
    before = deepcopy(current)
    result = stage(current, APP, ["R2", "R1"])
    assert current == before
    scopes = result["scope"]["application_queries"]
    assert scopes["42/" + OTHER] == []
    assert [r["operation"] for r in scopes["42/" + APP]] == ["COUNT", "LIST", "LIST", "LIST"]
    assert all(r["subjects"] == ["urn:abc-val:inbound/R1", "urn:abc-val:inbound/R2"] for r in scopes["42/" + APP])


@pytest.mark.parametrize("rows", [[], ["R1", "R1"], ["R1", "UNAPPROVED"], ["../R1"]])
def test_no_implicit_row_authority(rows):
    with pytest.raises(ValueError):
        stage(manifest(), APP, rows)


def test_reject_in_place_edit_and_wrong_application():
    current = manifest()
    for app in (OTHER, "app_" + "c" * 24):
        with pytest.raises(ValueError):
            stage(current, app, ["R1"])
    current["mapping_id"] = "abc-val-replenishment"
    with pytest.raises(ValueError):
        stage(current, APP, ["R1"])
