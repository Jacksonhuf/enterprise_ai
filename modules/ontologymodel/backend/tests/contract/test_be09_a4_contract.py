"""A4 with real public A123/A6/B1/BE-02 services and synthetic storage and providers."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from cognitive_platform.be08_integration import CompatibilityApproval, ExactCompatibility
from cognitive_platform.domains.a_assets.a123_model import (
    Actor, Asset, AssetKind, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a4_model import (
    A4Error, AssociationKind, ContextLevel, DirectAssociation, DiscoverQuery, ExecutionCandidate,
    ExecutionConfigRef, Status, View,
)
from cognitive_platform.domains.a_assets.a4_rest import A4Request, a4_request
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a6_model import ConsumerDependency, ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_model import Version, level
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.main import app
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


ROOT, HIDDEN, TARGET, INACTIVE, C1, REGISTERED, ABSENT = (digit * 32 for digit in "1234567")
USER = Principal(PrincipalKind.USER, "fixture-owner")
APP = Principal(PrincipalKind.APPLICATION, "fixture-app")
AGENT = Principal(PrincipalKind.AGENT, "fixture-agent")
DIRECT, DELEGATED, AGENT_CALL = object(), object(), object()
NOW = datetime(2026, 11, 23, tzinfo=UTC)
DIGEST = "a" * 64
DEP = ConsumerDependency("be08.query", "orders-count", "b" * 64)
CALL = "9" * 32
STANDARD = ContextLevel.STANDARD
EXECUTION = ContextLevel.EXECUTION_CONTEXT


def scope(asset_id):
    return f"a1/asset/{asset_id}"


def repo(store):
    repository = Mock()
    repository.transaction.side_effect = lambda **kwargs: nullcontext(store)
    return repository


@pytest.fixture
def boundary():
    identity, policy, a123_store, a6_store, b1_store = (Mock() for _ in range(5))
    contexts = {
        DIRECT: SecurityContext(CallMode.DIRECT, USER, source="fixture"),
        DELEGATED: SecurityContext(CallMode.DELEGATED, USER, APP, "fixture"),
        AGENT_CALL: SecurityContext(CallMode.DELEGATED, USER, AGENT, "fixture"),
    }
    identity.authenticate.side_effect = contexts.get
    blocked = {(p, "a4.discover", scope(HIDDEN)) for p in (USER, APP, AGENT)}
    blocked.update((p, "a4.discover.governance", scope(HIDDEN)) for p in (USER, APP, AGENT))
    blocked.update((p, "a4.context.summary", scope(HIDDEN)) for p in (USER, APP, AGENT))
    blocked.update((p, "a4.owner.read", scope(ROOT)) for p in (USER, APP, AGENT))

    def grant(principal, request):
        permitted = frozenset(value for value in request.scope if (principal, request.action, value) not in blocked)
        return Grant(principal, request.action, request.resource, permitted) if permitted else None

    policy.grant.side_effect = grant
    providers = {"identity_provider": identity, "policy_provider": policy}
    rows, events = {}, {}
    for asset_id in (ROOT, HIDDEN, TARGET, INACTIVE, C1, REGISTERED):
        kind = AssetKind.C1_RESOURCE if asset_id == C1 else AssetKind.B1_MODEL
        ref = ProfessionalRef(kind, f"model-{asset_id[0]}", "" if kind is AssetKind.C1_RESOURCE else "supply")
        meta = Metadata("Asset " + asset_id[0], "Public metadata", ("supply",), ("B1",), ("SEMANTIC_MODEL",), ("qa",))
        rows[asset_id] = Asset(asset_id, ProfessionalSnapshot(ref, meta.name, "SEMANTIC_MODEL"), NOW, NOW,
                               Actor("test-actor"), meta, Responsibility(SubjectRef("USER", USER.subject)))
    a123_store.list_assets.side_effect = lambda ids: tuple(rows[item] for item in reversed(ids) if item in rows)
    a123_store.get.side_effect = rows.get
    a6_store.latest.side_effect = events.get
    a6_store.append.side_effect = lambda event: events.update({event.version.asset_id: event})
    validation = tuple(level(stage, "PASSED" if stage < 4 else "NOT_APPLICABLE", "fixture") for stage in range(1, 5))
    b1_store.model.side_effect = lambda key: {"key": key, "label": "Supply vocabulary"}
    b1_store.version.side_effect = lambda key, lock=False: {"id": key, "digest": DIGEST, "validation": validation}
    b1_store.members.return_value = (("fixture.ttl", b"private package body", DIGEST),)
    b1_store.reviews.return_value = ({"revision": 1, "outcome": "APPROVED", "created_at": NOW},)
    b1 = B1Service(repo(b1_store), **providers)
    assets = AssetService(repo(a123_store), Mock(), **providers)
    reviewer = Mock()
    reviewer.verify.side_effect = lambda claim: ReviewerAuthorization(claim, ReviewDecision.ALLOW, "review-1")
    adapter = B1LifecycleAdapter(b1, reviewer_verifier=reviewer)
    lifecycle = LifecycleService(repo(a6_store), assets, adapter, **providers)
    for asset_id in (ROOT, HIDDEN, TARGET, INACTIVE):
        lifecycle.activate(DIRECT, asset_id, ProfessionalVersion(rows[asset_id].snapshot.ref, "v1"),
                           expected_revision=0, reason="fixture")
    lifecycle.deactivate(DIRECT, INACTIVE, expected_revision=1, reason="fixture")
    a123_store.reset_mock()
    a6_store.reset_mock()
    b1_store.reset_mock()

    discover, associations, references, registry = (Mock() for _ in range(4))
    discover.asset_ids.return_value = (TARGET, ROOT, INACTIVE, C1, REGISTERED)
    associations.read_direct.return_value = (
        DirectAssociation(ROOT, AssociationKind.SOURCE, TARGET),
        DirectAssociation(ROOT, AssociationKind.SOURCE, HIDDEN),
        DirectAssociation(TARGET, AssociationKind.DEPENDS_ON, INACTIVE),
    )
    initial = events[ROOT].version
    references.read.return_value = ExecutionCandidate(initial, DEP, CALL)
    registry.find.return_value = CompatibilityApproval(DEP, initial, "proof-1")
    service = A4Service(assets, lifecycle, b1, adapter, access=AccessControl(identity, policy),
                        discovery_scope=discover, associations=associations,
                        execution_references=references, compatibility=ExactCompatibility(registry))
    return SimpleNamespace(service=service, rows=rows, events=events, discover=discover, associations=associations,
                           references=references, registry=registry, blocked=blocked, lifecycle=lifecycle,
                           a123_store=a123_store, a6_store=a6_store, b1_store=b1_store, reviewer=reviewer)


def ids(result):
    return [item["asset_id"] for item in result["items"]]


def test_discover_filters_before_page_and_reads_only_scoped_ids(boundary):
    query = DiscoverQuery(domain="supply", kind="B1_MODEL", category="B1", technical_type="SEMANTIC_MODEL",
                          tag="qa", limit=1)
    first = boundary.service.discover(DELEGATED, query)
    assert ids(first) == [ROOT] and first["next_after"] == ROOT
    boundary.discover.asset_ids.return_value += (HIDDEN, ABSENT)
    assert boundary.service.discover(DELEGATED, query) == first
    assert HIDDEN not in boundary.a123_store.list_assets.call_args.args[0]
    assert HIDDEN not in [call.args[0] for call in boundary.a6_store.latest.call_args_list]
    second = boundary.service.discover(DELEGATED, replace(query, after=first["next_after"]))
    assert ids(second) == [TARGET] and second["next_after"] is None
    assert boundary.service.discover(DELEGATED, replace(query, after=HIDDEN)) == second
    assert boundary.service.discover(DELEGATED, replace(query, after=TARGET)) == {"items": [], "next_after": None}


@pytest.mark.parametrize("filters", [{"domain": "other"}, {"kind": "C1_RESOURCE"}, {"category": "B2"},
                                     {"technical_type": "DOCUMENT"}, {"tag": "other"}])
def test_discover_classification_filters(boundary, filters):
    assert ids(boundary.service.discover(DIRECT, DiscoverQuery(**filters))) == []


def test_governance_is_independent_and_only_reads_registered_supported_assets(boundary):
    query = DiscoverQuery(view=View.GOVERNANCE)
    assert ids(boundary.service.discover(DIRECT, query)) == [ROOT, TARGET, INACTIVE, C1, REGISTERED]
    assert ids(boundary.service.discover(DIRECT, replace(query, status=Status.INACTIVE))) == [INACTIVE]
    assert ids(boundary.service.discover(DIRECT, replace(query, status=Status.REGISTERED))) == [C1, REGISTERED]
    assert ids(boundary.service.discover(DIRECT, replace(query, kind="C1_RESOURCE"))) == [C1]
    boundary.blocked.add((AGENT, "a4.discover.governance", "a4/catalog/governance"))
    with pytest.raises(AuthorizationDenied):
        boundary.service.discover(AGENT_CALL, query)


@pytest.mark.parametrize("action", ["a4.discover", "a123.read", "a6.read"])
def test_client_scope_excludes_asset_before_a1_query(boundary, action):
    boundary.blocked.add((APP, action, scope(ROOT)))
    without_root = boundary.service.discover(DELEGATED, DiscoverQuery(limit=1))
    assert ids(without_root) == [TARGET] and without_root["next_after"] is None
    assert ROOT not in boundary.a123_store.list_assets.call_args.args[0]
    assert ROOT not in [call.args[0] for call in boundary.a6_store.latest.call_args_list]


def test_summary_needs_no_discover_or_b1_grant_and_protects_owner(boundary):
    boundary.blocked.add((USER, "a4.discover", "a4/catalog/consumer"))
    payload = boundary.service.get_context(DIRECT, ROOT)
    assert set(payload) == {"asset", "level"}
    assert payload["asset"]["version"] == {"package_version": "v1", "activation_revision": 1}
    assert payload["asset"]["owner"] is None
    boundary.b1_store.version.assert_not_called()
    boundary.blocked.remove((USER, "a4.owner.read", scope(ROOT)))
    assert boundary.service.get_context(DIRECT, ROOT)["asset"]["owner"]["subject"] == USER.subject
    boundary.blocked.add((USER, "a4.context.summary", scope(ROOT)))
    with pytest.raises(AuthorizationDenied):
        boundary.service.get_context(DIRECT, ROOT)


@pytest.mark.parametrize("fault", ["hidden-owner-change", "owner-permission-revoked"])
def test_optional_owner_change_is_cropped_without_changing_required_result(boundary, fault):
    if fault == "owner-permission-revoked":
        boundary.blocked.remove((USER, "a4.owner.read", scope(ROOT)))

    def mutate(evidence, asset_id, *, limit):
        if fault == "hidden-owner-change":
            boundary.rows[ROOT] = replace(boundary.rows[ROOT], responsibility_revision=2,
                                          responsibility=Responsibility(SubjectRef("USER", "new-private-owner")))
        else:
            boundary.blocked.add((USER, "a4.owner.read", scope(ROOT)))
        return ()

    boundary.associations.read_direct.side_effect = mutate
    result = boundary.service.get_context(DIRECT, ROOT, level=STANDARD)
    assert result["asset"]["owner"] is None
    assert "new-private-owner" not in repr(result)


@pytest.mark.parametrize("evidence", [DIRECT, DELEGATED, AGENT_CALL])
def test_standard_exact_b1_version_and_visible_direct_link(boundary, evidence):
    result = boundary.service.get_context(evidence, ROOT, level=STANDARD)
    assert result["professional"] == {"model_label": "Supply vocabulary", "package_digest": DIGEST,
                                      "technical_validation": "PASSED", "review_revision": 1}
    assert result["associations"] == {"visibility": "VISIBLE_ONLY", "items": [
        {"kind": "SOURCE", "target_asset_id": TARGET},
    ]}
    assert "private package body" not in repr(result) and HIDDEN not in repr(result)
    assert all(call.args[1] == ROOT and call.kwargs["limit"] == 8
               for call in boundary.associations.read_direct.call_args_list)


@pytest.mark.parametrize(("principal", "evidence", "action", "target"), [
    (USER, DELEGATED, "a4.context.summary", scope(ROOT)),
    (APP, DELEGATED, "a123.read", scope(ROOT)),
    (AGENT, AGENT_CALL, "a6.read", scope(ROOT)),
    (AGENT, AGENT_CALL, "a4.context.standard", scope(ROOT)),
    (APP, DELEGATED, "b1.read", "b1/model/supply/model-1"),
    (USER, AGENT_CALL, "b1.read", "b1/model/supply/model-1/version/v1"),
])
def test_standard_requires_each_identity_and_exact_action(boundary, principal, evidence, action, target):
    boundary.blocked.add((principal, action, target))
    with pytest.raises(AuthorizationDenied):
        boundary.service.get_context(evidence, ROOT, level=STANDARD)


def test_discoverability_grants_no_professional_content_access(boundary):
    boundary.blocked.add((APP, "b1.read", "b1/model/supply/model-1/version/v1"))
    assert ROOT in ids(boundary.service.discover(DELEGATED))
    assert boundary.service.get_context(DELEGATED, ROOT)["level"] == "SUMMARY"
    with pytest.raises(AuthorizationDenied):
        boundary.service.get_context(DELEGATED, ROOT, level=STANDARD)


def test_optional_associations_are_bounded_and_unavailable_is_explicit(boundary):
    edge = DirectAssociation(ROOT, AssociationKind.SOURCE, TARGET)
    for failure in ((edge,) * 9, TimeoutError("token=private")):
        if isinstance(failure, Exception):
            boundary.associations.read_direct.side_effect = failure
        else:
            boundary.associations.read_direct.return_value = failure
        result = boundary.service.get_context(DELEGATED, ROOT, level=STANDARD)
        assert result["associations"] == {"visibility": "UNAVAILABLE", "items": []}
    assert TARGET not in [call.args[0] for call in boundary.a123_store.get.call_args_list]


def test_association_revocation_crops_target_without_disclosing_identity(boundary):
    edges = boundary.associations.read_direct.return_value

    def revoke(evidence, asset_id, *, limit):
        if boundary.associations.read_direct.call_count == 2:
            boundary.blocked.add((APP, "a4.associations.read", f"a4/link/{ROOT}/SOURCE/{TARGET}"))
        return edges

    boundary.associations.read_direct.side_effect = revoke
    result = boundary.service.get_context(DELEGATED, ROOT, level=STANDARD)
    assert result["associations"] == {"visibility": "VISIBLE_ONLY", "items": []}
    assert TARGET not in repr(result)


def test_execution_only_references_trusted_compatible_dependency(boundary):
    result = boundary.service.get_context(DELEGATED, ROOT, level=EXECUTION)["execution"]
    assert result["status"] == "COMPATIBLE"
    assert result["references"] == {"dependency": {"resource": DEP.resource, "object_id": DEP.object_id,
                                                  "revision": DEP.revision},
                                    "compatibility_ref": "proof-1", "evidence_id": CALL, "config_ref": None}
    boundary.references.execute.assert_not_called()
    boundary.registry.execute.assert_not_called()
    boundary.blocked.add((APP, "a4.execution.evidence", f"be08/evidence/{CALL}"))
    second = boundary.service.get_context(DELEGATED, ROOT, level=EXECUTION)["execution"]
    assert second["status"] == "COMPATIBLE" and second["references"]["evidence_id"] is None
    boundary.references.read.return_value = ExecutionCandidate(
        boundary.events[ROOT].version,
        DEP,
        CALL,
        ExecutionConfigRef(ROOT, "orders-count", 1, "c" * 64),
    )
    bound = boundary.service.get_context(DELEGATED, ROOT, level=EXECUTION)["execution"]
    assert bound["references"]["config_ref"] == {
        "asset_id": ROOT,
        "mapping_id": "orders-count",
        "revision": 1,
        "digest": "c" * 64,
    }


@pytest.mark.parametrize("field,value", [
    ("asset_id", TARGET),
    ("mapping_id", "new-mapping"),
    ("revision", 2),
    ("digest", "d" * 64),
    (None, None),
])
def test_execution_config_drift_fails_closed_with_same_dependency_and_proof(boundary, field, value):
    config = ExecutionConfigRef(ROOT, "orders-count", 1, "c" * 64)
    candidate = replace(boundary.references.read.return_value, config_ref=config)
    current = replace(config, **{field: value}) if field else None
    boundary.references.read.side_effect = [candidate, replace(candidate, config_ref=current)]

    result = boundary.service.get_context(DELEGATED, ROOT, level=EXECUTION)["execution"]

    assert result["status"] == "NOT_READY"
    assert result["references"] is None


def test_evidence_revocation_keeps_compatible_reference_and_crops_call_id(boundary):
    candidate = boundary.references.read.return_value

    def revoke(evidence, version):
        if boundary.references.read.call_count == 2:
            boundary.blocked.add((APP, "a4.execution.evidence", f"be08/evidence/{CALL}"))
        return candidate

    boundary.references.read.side_effect = revoke
    result = boundary.service.get_context(DELEGATED, ROOT, level=EXECUTION)["execution"]
    assert result["status"] == "COMPATIBLE" and result["references"]["evidence_id"] is None


@pytest.mark.parametrize("fault", ["missing", "forged", "revoked", "wrong-candidate", "denied", "outage"])
def test_execution_proof_failure_closes_readiness(boundary, fault):
    approval = boundary.registry.find.return_value
    if fault == "missing":
        boundary.references.read.return_value = None
    elif fault == "forged":
        boundary.registry.find.return_value = replace(approval, dependency=replace(DEP, object_id="stale"))
    elif fault == "revoked":
        boundary.registry.find.side_effect = [approval, None]
    elif fault == "wrong-candidate":
        boundary.references.read.return_value = ExecutionCandidate(boundary.events[TARGET].version, DEP, CALL)
    elif fault == "denied":
        boundary.blocked.add((APP, "a4.execution.references", f"a4/dependency/{DEP.resource}/{DEP.object_id}/{DEP.revision}"))
    else:
        boundary.references.read.side_effect = TimeoutError("private backend")
    result = boundary.service.get_context(DELEGATED, ROOT, level=EXECUTION)["execution"]
    assert result["status"] == "NOT_READY" and result["references"] is None


def test_a6_deactivate_reactivate_and_never_fall_back_to_v1(boundary):
    boundary.lifecycle.deactivate(DIRECT, ROOT, expected_revision=1, reason="fixture")
    assert ROOT not in ids(boundary.service.discover(DIRECT))
    with pytest.raises(AuthorizationDenied):
        boundary.service.get_context(DIRECT, ROOT)
    governance = boundary.service.get_context(DIRECT, ROOT, view=View.GOVERNANCE)["asset"]
    assert governance["status"] == "INACTIVE" and governance["lifecycle_revision"] == 2
    boundary.lifecycle.activate(DIRECT, ROOT, ProfessionalVersion(boundary.rows[ROOT].snapshot.ref, "v2"),
                                expected_revision=2, reason="fixture")
    assert boundary.service.get_context(DIRECT, ROOT, level=STANDARD)["asset"]["version"] == {
        "package_version": "v2", "activation_revision": 3,
    }
    boundary.b1_store.version.reset_mock()
    boundary.blocked.add((USER, "b1.read", "b1/model/supply/model-1/version/v2"))
    with pytest.raises(AuthorizationDenied):
        boundary.service.get_context(DIRECT, ROOT, level=STANDARD)
    boundary.b1_store.version.assert_not_called()


@pytest.mark.parametrize("drift", ["lifecycle", "digest", "validation", "review", "permission", "summary"])
def test_required_drift_during_aggregation_fails_closed(boundary, drift):
    def mutate(evidence, asset_id, *, limit):
        if drift == "lifecycle":
            boundary.lifecycle.deactivate(DIRECT, ROOT, expected_revision=1, reason="fixture")
        elif drift in ("digest", "validation"):
            version = boundary.b1_store.version.side_effect
            patch = {"digest": "c" * 64} if drift == "digest" else {"validation": ()}
            boundary.b1_store.version.side_effect = lambda key: {**version(key), **patch}
        elif drift == "review":
            boundary.b1_store.reviews.return_value = ({"revision": 2, "outcome": "REJECTED", "created_at": NOW},)
        elif drift == "permission":
            boundary.blocked.add((USER, "b1.read", "b1/model/supply/model-1/version/v1"))
        else:
            boundary.b1_store.model.side_effect = lambda key: {"key": key, "label": "Revised vocabulary"}
        boundary.associations.read_direct.side_effect = None
        return ()

    boundary.associations.read_direct.side_effect = mutate
    with pytest.raises((AuthorizationDenied, A4Error)):
        boundary.service.get_context(DIRECT, ROOT, level=STANDARD)


def test_http_default_closed_and_real_public_offline_chain(boundary, monkeypatch):
    path = f"/api/a4/assets/{ROOT}/context"
    with TestClient(app) as client:
        default = client.get(path, headers={"X-User": USER.subject, "X-Application": APP.subject})
        assert default.status_code == 503 and default.headers["cache-control"] == "no-store"
        assert client.get("/health").status_code == 200
        monkeypatch.setitem(app.dependency_overrides, a4_request, lambda: A4Request(boundary.service, DELEGATED))
        result = client.get(path, params={"level": "STANDARD"})
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert result.json()["professional"]["review_revision"] == 1
        page = client.get("/api/a4/assets?limit=1&domain=supply")
        assert page.status_code == 200 and ids(page.json()) == [ROOT]
        hidden = client.get(f"/api/a4/assets/{HIDDEN}/context")
        absent = client.get(f"/api/a4/assets/{ABSENT}/context")
        assert hidden.status_code == absent.status_code == 404 and hidden.content == absent.content
        for query in ("limit=21", "limit=1&limit=2", "after=private-input", "asset_ids=private-input",
                      "status=INACTIVE", "tag=" + "z" * 2049):
            error = client.get("/api/a4/assets?" + query)
            assert error.status_code == 400 and error.json() == {"error": {"code": "INVALID_REQUEST"}}
        boundary.b1_store.version.side_effect = RuntimeError("password=example")
        error = client.get(path, params={"level": "STANDARD"})
        assert error.status_code == 503 and error.json() == {"error": {"code": "UNAVAILABLE"}}
