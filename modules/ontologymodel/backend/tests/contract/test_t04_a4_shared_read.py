"""SC-05/03/06/08. No fixture in this module is a source of real approvals."""

from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.contract.test_a4_consumer_bundle import (
    KEY, METHOD, METRIC, OTHER, RESOURCE, RULE, TERM, host, request,
)
from backend.tests.contract.test_t04_cr03_contract import setup, env
from cognitive_platform.domains.a_assets.a4_bundle import _coverage, project_rule
from cognitive_platform.domains.a_assets.a4_consumer import _professional
from cognitive_platform.domains.a_assets.a4_model import (
    A4Error, ContextBudget, ContextLevel, ContextReference, DiscoverQuery, ExactReference, KnowledgeQuery, View,
)
from cognitive_platform.domains.a_assets.be13_professional import CompatibilityProof
from cognitive_platform.domains.b_cognition.b2_model import B2Error
from cognitive_platform.shared.errors import AuthorizationDenied


@pytest.fixture
def reader(host):
    return host.providers.a4._service, host.scene.security.first


def test_discovery_does_not_require_use(host, reader):
    service, evidence = reader
    scene = host.scene
    scene.lifecycle.latest_many = lambda ids: {key: scene.lifecycle.latest(key) for key in ids}
    service._cursor_key = b"x" * 32
    service._projection.read = lambda _: {}
    found = service.discover(evidence, DiscoverQuery(query="展场运营", include_related=False))
    assert {TERM, RULE, METRIC, METHOD} <= {row["asset_id"] for row in found["items"]}
    assert service.discover(evidence, DiscoverQuery(query="开馆", include_related=False))["items"][0]["asset_id"] == TERM
    result = service.read_context(evidence, ContextReference(TERM))
    assert {i["asset"]["asset_id"] for i in result["contents"]} == {TERM, OTHER}
    assert result["execution_readiness"] == "UNKNOWN"


def test_one_and_many_exact_local_scope(host, reader):
    service, evidence = reader
    root = ContextReference(METHOD, steps=("S2",))
    one = service.read_context(evidence, root, depth=2)
    same = host.providers.a4.get_context_bundle(evidence, KnowledgeQuery((root,), depth=2))
    assert dict(one, observed_at=None) == dict(same, observed_at=None)
    method = one["contents"][0]["professional"]["definition"]
    assert [step["id"] for step in method["steps"]] == ["S1", "S2"]
    assert method["steps"][1]["prerequisites"] == ["S1"] and method["limitations"]
    assert one["dependency_coverage"] == "PENDING" and "CONDITION_PENDING" in one["limits"]
    edge = next(e for e in one["relations"] if e["necessity"] == "CONDITIONAL")
    assert edge["condition_state"] == "PENDING" and edge["condition"] and not edge["included"]
    many = service.get_context_bundle(evidence, KnowledgeQuery((root, ContextReference(TERM), root), depth=2))
    assert len(many["primary"]) == 2
    target, = [i for i in many["contents"] if i["reference"]["asset_id"] == TERM]
    assert target["roles"] == ["PRIMARY", "PROFESSIONAL_DEPENDENCY"]
    assert many["relations"][target["incoming"][0]]["source"]["asset_id"] == METHOD
    partial = service.read_context(evidence, ContextReference(METHOD, steps=("S1",)), depth=2)
    assert partial["dependency_coverage"] == "COVERED" and RESOURCE not in json.dumps(partial)
    assert partial["relations"][0]["position"] == "method"
    with pytest.raises(A4Error):
        service.read_context(evidence, ContextReference(TERM, steps=("S1",)))
    with pytest.raises(A4Error):
        service.read_context(evidence, ContextReference(METHOD, steps=("unknown",)))


@pytest.mark.parametrize("decision, state", [(True, "REQUIRED"), (False, "NOT_TRIGGERED"), (None, "PENDING")])
def test_condition_from_authority(reader, decision, state):
    service, evidence = reader
    service._condition_reader = SimpleNamespace(read=lambda token, version, use: decision)
    result = service.read_context(evidence, ContextReference(METHOD), depth=2)
    edge = next(i for i in result["relations"] if "condition_state" in i)
    assert edge["condition_state"] == state and edge["included"] is bool(decision)
    assert (result["dependency_coverage"] == "PENDING") == (decision is None)
    assert result["execution_readiness"] == "UNKNOWN"


def test_drift_invalid_decision_and_unproven_dependency(reader, host):
    service, evidence = reader
    root = ContextReference(METHOD)
    for values in ([False, True], ["true"], [RuntimeError("private")]):
        service._condition_reader = Mock(read=Mock(side_effect=values))
        with pytest.raises(A4Error, match="UNAVAILABLE"):
            service.read_context(evidence, root)
    service._condition_reader = Mock(read=Mock(return_value=True))
    host.scene.security.denied.add(("offline-app", "c1.read"))
    with pytest.raises(AuthorizationDenied):
        service.read_context(evidence, root)


@pytest.mark.parametrize("subject", ["first", "offline-app"])
@pytest.mark.parametrize("action", ["a4.associations.read", "a4.context.standard", "a6.read"])
def test_dual_grant_and_cross_tenant(reader, host, subject, action):
    service, evidence = reader
    root = ContextReference(TERM)
    service.read_context(evidence, root)
    with pytest.raises(AuthorizationDenied):
        service.read_context(host.scene.security.second, root)
    host.scene.security.denied.add((subject, action))
    with pytest.raises(AuthorizationDenied) as caught:
        service.read_context(evidence, root)
    assert OTHER not in str(caught.value)


def test_exact_coordinates_and_budget(reader, host):
    service, evidence = reader
    version = host.scene.lifecycle.latest(TERM).version
    exact = ExactReference(version.key.version, version.digest, version.lifecycle_revision)
    result = service.read_context(evidence, ContextReference(TERM, exact), depth=0)
    assert result["dependency_coverage"] == "INCOMPLETE" and result["completeness"] == "LIMITED"
    for changes in (dict(version="3"), dict(digest="0"*64), dict(activation_revision=2)):
        with pytest.raises(AuthorizationDenied):
            service.read_context(evidence, ContextReference(TERM, replace(exact, **changes)))
    for limits in (dict(units=1), dict(relations=1), dict(response_bytes=30)):
        with pytest.raises(A4Error, match="RESPONSE_LIMIT"):
            service.read_context(evidence, ContextReference(METRIC), budget=ContextBudget(**limits))
    with pytest.raises(A4Error):
        KnowledgeQuery((ContextReference(TERM),), level=ContextLevel.SUMMARY)


def test_related_only_and_filtered_reverse_navigation(reader, host):
    service, evidence = reader
    query = KnowledgeQuery((ContextReference(KEY.asset_id), ContextReference(OTHER)), include_related=True)
    result = service.get_context_bundle(evidence, query)
    edge, = result["relations"]
    assert edge["role"] == "AUXILIARY_RELATED" and result["contents"][1]["incoming"] == [0]
    host.scene.security.denied.add(("first", "a5.association.read"))
    result = service.get_context_bundle(evidence, query)
    assert not result["relations"] and not result["contents"][1]["incoming"]
    assert result["dependency_coverage"] == "COVERED"


def test_v2_authorized_candidate_projection_and_legacy_rejection(env):
    contract = env.contract
    args = {i.name: dict(datatype="string", value="key") for i in contract.expression.inputs}
    args.update(at=dict(datatype="date", value="2026-06-10"),
                need=dict(datatype="decimal", unit="EA", scale=4, value="20.0000"))
    projected = project_rule(contract, args)
    assert projected["bindings"]["need"]["value"] == "20.0000"
    assert projected["inputs"][-1]["max_precision"] == 30
    assert projected["expression"] == contract.expression.model_dump(mode="json")
    assert projected["technical_failure"] == "NO_CONCLUSION" and len(projected["outcomes"]) == 4
    assert len(projected["dependencies"]) == 3
    for bad in (20.0, 20, "20", "020.0000", "2e1", "20.00001"):
        with pytest.raises(B2Error):
            project_rule(contract, dict(args, need=dict(args["need"], value=bad)))
    for expression in (projected["expression"], dict(schema_version=2, inputs=[]),
                       dict(schema_version=1, inputs=[args["need"]])):
        with pytest.raises(A4Error, match="UNAVAILABLE"):
            _professional("B2_RULE", {"definition": dict(env.values["cr03"].model_dump(), expression=expression)})


def test_bound_knowledge_cannot_use_latest_without_proof(reader, host):
    service, evidence = reader
    version = host.scene.lifecycle.latest(METHOD).version
    row = service._knowledge(SimpleNamespace(need=lambda f, *a: f(evidence, *a)), version)
    use = row.definition.references[0]
    latest = use.model_copy(update={"mode": "LATEST_COMPATIBLE",
                                   "target": use.target.model_copy(update={"digest": "e"*64})})
    formal = service._formal_references
    with pytest.raises(AuthorizationDenied):
        formal.resolve(evidence, latest)
    formal._compatibility = SimpleNamespace(read=lambda _, old, new: CompatibilityProof(old, new, "approved"))
    assert formal.resolve(evidence, latest).compatibility_ref == "approved"
    with pytest.raises(AuthorizationDenied):
        formal.resolve(evidence, latest.model_copy(update={"mode": "EXACT"}))


def test_optional_on_demand_and_redaction(host, reader, monkeypatch):
    service, evidence = reader
    original = service._knowledge

    def fixture(observation, version):
        row = original(observation, version)
        required, other = row.definition.references
        optional = other.model_copy(update={"necessity": "OPTIONAL", "condition": None})
        return replace(row, definition=row.definition.model_copy(update={"references": (required, optional)}))

    monkeypatch.setattr(service, "_knowledge", fixture)
    root = ContextReference(METHOD)
    minimal = service.read_context(evidence, root, depth=2)
    assert RESOURCE not in json.dumps(minimal)
    full = service.read_context(evidence, root, depth=2, include_optional=True)
    assert any(edge["necessity"] == "OPTIONAL" and edge["included"] for edge in full["relations"])
    limited = service.read_context(evidence, root, depth=2, include_optional=True, budget=ContextBudget(units=3))
    assert RESOURCE not in json.dumps(limited) and "BUDGET" in limited["limits"]
    host.scene.security.denied.add(("offline-app", "c1.read"))
    redacted = service.read_context(evidence, root, depth=2, include_optional=True)
    assert dict(redacted, observed_at=None) == dict(minimal, observed_at=None)


def test_required_graph_cycle_across_two_depth_limited_roots():
    def edge(source, target):
        return dict(source=dict(asset_id=source), target=dict(asset_id=target), necessity="REQUIRED",
                    role="PROFESSIONAL_DEPENDENCY", included=True)

    graph = dict(relations=[edge("a", "b"), edge("b", "a")], contents=[])
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        _coverage(graph)
    graph["relations"][1].update(role="AUXILIARY_RELATED")
    _coverage(graph)
    assert graph["dependency_coverage"] == "COVERED"


def test_unapproved_and_scope_change(host, reader, monkeypatch):
    service, evidence = reader
    root = ContextReference(TERM)
    original = service._approvals.read_approval
    monkeypatch.setattr(service._approvals, "read_approval", lambda *args: None)
    with pytest.raises(AuthorizationDenied):
        service.read_context(evidence, root)
    monkeypatch.setattr(service._approvals, "read_approval", original)
    security = host.scene.security
    granted = security.asset_ids(evidence, View.CONSUMER)
    monkeypatch.setattr(security, "asset_ids", Mock(side_effect=[granted, granted, (TERM,)]))
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        service.read_context(evidence, root)


def test_no_silent_v2_downgrade_even_without_decimal(env):
    expression = env.contract.expression.model_copy(update=dict(policy="REQUIRE_COMPLETE", constraint="SOFT"))
    projected = project_rule(replace(env.contract, expression=expression))
    assert projected["expression"]["policy"] == "REQUIRE_COMPLETE"
    assert projected["expression"]["constraint"] == "SOFT"
    assert projected["expression"]["applies"] != projected["expression"]["decision"]
    assert "conclusion" not in projected


def test_public_query_cannot_claim_condition_or_policy(host):
    for field in ("include_optional", "conditions", "condition_reader", "execution_readiness"):
        response = request(host, METHOD, **{field: True})
        assert response.status_code == 400 and response.headers["cache-control"] == "no-store"


def test_expired_observation_and_late_permission_change(reader, host, monkeypatch):
    service, evidence = reader
    security = host.scene.security
    original = service._candidate_ids

    def revoke(*args):
        result = original(*args)
        if revoked.call_count == 3:
            security.denied.add(("first", "a4.context.standard"))
        return result

    revoked = Mock(side_effect=revoke)
    monkeypatch.setattr(service, "_candidate_ids", revoked)
    with pytest.raises(AuthorizationDenied):
        service.read_context(evidence, ContextReference(TERM))
    security.denied.clear()
    monkeypatch.setattr("cognitive_platform.domains.a_assets.a4_service.monotonic",
                        Mock(side_effect=[1.0, 20.0]))
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        service.read_context(evidence, ContextReference(TERM))


def test_incomplete_owner_read_never_claims_coverage(reader, monkeypatch):
    service, evidence = reader
    monkeypatch.setattr(service._b2, "dependencies", lambda *args: ())
    with pytest.raises(A4Error, match="UNAVAILABLE"):
        service.read_context(evidence, ContextReference(METRIC))


def test_inactive_version_never_serves_candidate(reader, host):
    from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus

    service, evidence = reader
    history = host.scene.lifecycle
    history.append(replace(history.latest(RULE), revision=2, status=LifecycleStatus.INACTIVE))
    with pytest.raises(AuthorizationDenied):
        service.read_context(evidence, ContextReference(RULE))
