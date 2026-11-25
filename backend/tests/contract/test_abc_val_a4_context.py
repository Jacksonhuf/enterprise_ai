"""A4 reference readback through the real application services with isolated stores."""

from dataclasses import replace
from unittest.mock import Mock

import pytest

from backend.tests.contract.test_abc_val_scenario import active, scenario
from cognitive_platform.domains.a_assets import a4_service
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextLevel, OBSERVATION_SECONDS
from scripts.poc.abc_val.scenario import MAPPING_ID


@pytest.fixture
def context(scenario, active):
    snapshot = scenario.approve_count()
    result = scenario.be08.execute(scenario.vip, scenario.runtime_key.asset_id, MAPPING_ID)
    assert result.snapshot == snapshot
    scenario.context.evidence_id = result.evidence_id
    return result


def execution(scenario, evidence=None):
    return scenario.a4.get_context(
        scenario.vip if evidence is None else evidence, scenario.runtime_key.asset_id,
        level=ContextLevel.EXECUTION_CONTEXT,
    )["execution"]


def test_context_reuses_fresh_c2_observation_and_does_not_write(scenario, context, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("A4 must only read through the context projection")

    recheck = Mock(wraps=scenario.c2.get_runtime_status)
    derive = Mock(wraps=scenario.a5.derivation_input)
    lookup = Mock(wraps=scenario.store.lookup)
    monkeypatch.setattr(scenario.c2, "get_runtime_status", recheck)
    monkeypatch.setattr(scenario.a5, "derivation_input", derive)
    monkeypatch.setattr(scenario.store, "lookup", lookup)
    monkeypatch.setattr(scenario.be08, "describe_dependencies", unexpected)
    monkeypatch.setattr(scenario.store, "append", unexpected)
    monkeypatch.setattr(scenario.audit, "record", unexpected)
    monkeypatch.setattr(scenario.c2._ontop, "_fetch", unexpected)

    expected = context.snapshot.dependency()
    pointer = scenario.c2.get_runtime_pointer(scenario.vip, scenario.runtime_key)
    for _ in range(3):
        result = execution(scenario)
        assert result["status"] == "COMPATIBLE"
        assert result["references"]["evidence_id"] == context.evidence_id
        assert result["references"]["dependency"]["revision"] == expected.revision
    assert (recheck.call_count, derive.call_count, lookup.call_count) == (6, 6, 6)
    assert scenario.c2.get_runtime_pointer(scenario.vip, scenario.runtime_key) == pointer


def test_other_subject_gets_no_evidence_and_cannot_read_row(scenario, context, monkeypatch):
    lookup = Mock(wraps=scenario.store.lookup)
    monkeypatch.setattr(scenario.store, "lookup", lookup)
    result = execution(scenario, scenario.key_user)
    assert result["status"] == "COMPATIBLE"
    assert result["references"]["evidence_id"] is None
    lookup.assert_not_called()


@pytest.mark.parametrize("state", ("missing", "failed", "dependency_mismatch", "revoked_during_read"))
def test_evidence_unavailable_or_no_longer_authorized_is_omitted(scenario, context, monkeypatch, state):
    record = scenario.store.rows[context.evidence_id]
    if state == "missing":
        scenario.store.rows.pop(context.evidence_id)
    elif state == "failed":
        scenario.store.rows[context.evidence_id] = replace(record, status="FAILED", result_digest=None)
    elif state == "dependency_mismatch":
        scenario.store.rows[context.evidence_id] = replace(record, dependencies={
            **record.dependencies, "lifecycle_revision": record.dependencies["lifecycle_revision"] + 1,
        })
    else:
        read = scenario.reader.read

        def remove_grant(*args):
            value = read(*args)
            scenario.security.denied.add(("vip", "be08.evidence.read"))
            return value

        monkeypatch.setattr(scenario.reader, "read", remove_grant)
    result = execution(scenario)
    assert result["status"] == "COMPATIBLE"
    assert result["references"]["evidence_id"] is None


@pytest.mark.parametrize("change", ("publish", "revoke", "binding_unavailable", "intermediate_drift"))
def test_dependency_change_hides_execution_references(scenario, active, context, monkeypatch, change):
    def publish():
        draft = scenario.a5.revise(scenario.operator, MAPPING_ID, scenario.candidate, expected_revision=1)
        scenario.a5.publish(scenario.operator, MAPPING_ID, draft.revision, expected_generation=1)

    if change == "publish":
        publish()
    elif change == "revoke":
        scenario.a5.revoke(scenario.operator, MAPPING_ID, expected_generation=1)
    elif change == "binding_unavailable":
        scenario.endpoint.deployments.pop(active.ref)
    else:
        read = scenario.reader.read

        def change_after_evidence_read(*args):
            value = read(*args)
            publish()
            return value

        monkeypatch.setattr(scenario.reader, "read", change_after_evidence_read)
    result = execution(scenario)
    assert result["status"] == "NOT_READY"
    assert result["references"] is None


@pytest.mark.parametrize("drift", ("asset_id", "lifecycle_revision", "digest", "review_revision", "review_ref"))
def test_c2_projection_requires_exact_a6_version(scenario, context, drift):
    version = context.snapshot.asset
    replacement = "d" * 32 if drift == "asset_id" else "d" * 64 if drift == "digest" else "changed"
    if drift.endswith("revision"):
        replacement = getattr(version, drift) + 1
    assert scenario.queries.describe_context_snapshot(scenario.vip, replace(version, **{drift: replacement})) is None


def test_two_second_observation_budget_still_applies(scenario, context, monkeypatch):
    assert OBSERVATION_SECONDS == 2.0
    ticks = [10.0]
    read = scenario.reader.read

    def slow_read(*args):
        value = read(*args)
        ticks[0] += 1.01
        return value

    monkeypatch.setattr(a4_service, "monotonic", lambda: ticks[0])
    monkeypatch.setattr(scenario.reader, "read", slow_read)
    with pytest.raises(A4Error) as error:
        execution(scenario)
    assert error.value.code == "UNAVAILABLE"
