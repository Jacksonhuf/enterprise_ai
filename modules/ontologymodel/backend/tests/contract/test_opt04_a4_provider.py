"""OPT-04-02-A TEST_FIXTURE coverage through the production composition entry points."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from backend.tests.fixtures.int02_provider import KEY, OfflineScene
from cognitive_platform import abc_provider
from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_integration import CompatibilityApproval, ExactCompatibility, FixedQuery
from cognitive_platform.composition import TrustedHttpRuntime, compose_api
from cognitive_platform.domains.a_assets import a4_service
from cognitive_platform.domains.a_assets.a4_model import ContextQuery, ContextReference, ExecutionCandidate
from cognitive_platform.domains.a_assets.a5_associations import Endpoint, OrdinaryAssociation
from cognitive_platform.domains.a_assets.a5_model import A5Error
from cognitive_platform.domains.a_assets.a6_model import ConsumerDependency, LifecycleStatus
from cognitive_platform.domains.a_assets.a6_service import ReviewDecision, ReviewerAuthorization
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.c_resources.c2_model import Query, digest


CATALOG = "/api/a4/assets"
CONTEXT = f"{CATALOG}/{KEY.asset_id}/context"
PEER = "bd04a2a7cbb241d0a8b273c45b01f002"


@pytest.fixture
def scene():
    scene = OfflineScene()
    scene.mapping.outgoing_associations = Mock(return_value=())
    scene.mapping.get_association = Mock(return_value=None)
    scene.mapping.active_associations = Mock(return_value=())
    return scene


@contextmanager
def composed_client(providers, evidence):
    def unused_authoring(_):
        raise AssertionError("A4 must only use the host's request evidence callback")

    with TestClient(compose_api(providers, TrustedHttpRuntime(evidence, unused_authoring))) as client:
        yield client


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json() == {"error": {"code": code}}
    assert response.headers["Cache-Control"] == "no-store"


def test_default_provider_supplies_discover_summary_standard_and_bundle(scene):
    providers = scene.build()
    with composed_client(providers, lambda _: scene.security.first) as client:
        catalog = client.get(CATALOG)
        summary = client.get(CONTEXT)
        standard = client.get(CONTEXT, params={"level": "STANDARD"})
    for response in (catalog, summary, standard):
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
    assert [item["asset_id"] for item in catalog.json()["items"]] == [KEY.asset_id]
    assert summary.json()["asset"]["asset_id"] == KEY.asset_id
    assert summary.json()["asset"]["version"] == {
        "package_version": scene.exact.version,
        "activation_revision": scene.exact.activation_revision,
    }
    assert "professional" not in summary.json()
    assert standard.json()["asset"] == summary.json()["asset"]
    assert standard.json()["professional"] == {
        "model_label": "Offline orders",
        "package_digest": scene.exact.digest,
        "technical_validation": "PASSED",
        "review_revision": scene.version.review_revision,
    }
    assert standard.json()["associations"] == {"visibility": "VISIBLE_ONLY", "items": []}
    scene.mapping.outgoing_associations.assert_called()
    bundle = providers.a4.get_context_bundle(scene.security.first, ContextQuery(
        (ContextReference(KEY.asset_id, scene.exact),),
    ))
    assert bundle["contents"][0]["professional"]["definition"]["digest"] == scene.exact.digest


@pytest.mark.parametrize("option", ["identity_provider", "policy_provider", "discovery_scope", "reviewer_verifier"])
def test_missing_required_port_fails_before_io(scene, option):
    with pytest.raises(TypeError, match=option):
        abc_provider.build_abc_providers(**(scene.ports | {option: None}))


def test_host_without_evidence_cannot_use_client_supplied_identity(scene):
    read = Mock(side_effect=AssertionError("missing evidence must not enter discovery"))
    scene.security.asset_ids = read
    with composed_client(scene.build(), lambda _: None) as client:
        for path in (CATALOG, CONTEXT):
            assert_error(client.get(path, headers={"X-Tenant": "offline", "X-User": "first"}), 503, "UNAVAILABLE")
    read.assert_not_called()


@pytest.mark.parametrize("mode", ["denied", "other_tenant"])
def test_catalog_and_context_only_observe_current_authorized_candidates(scene, mode):
    security = scene.security
    foreign = replace(security.contexts[security.first], source="opt04a-fixture-other-tenant")
    security.contexts[security.second] = foreign
    # The fixture host partitions candidate supply by tenant. SecurityContext.source
    # here distinguishes fixture evidence sources, not a new tenant field.
    security.asset_ids = lambda evidence, _: (
        (KEY.asset_id,) if security.authenticate(evidence) == security.contexts[security.first] else ()
    )
    evidence = security.first
    if mode == "denied":
        security.denied.add(("offline-app", "a4.context.summary"))
        security.denied.add(("offline-app", "a123.read"))
    else:
        evidence = security.second
    with composed_client(scene.build(), lambda _: evidence) as client:
        catalog = client.get(CATALOG)
        assert catalog.status_code == 200 and catalog.json()["items"] == []
        assert_error(client.get(CONTEXT), 404, "NOT_FOUND")


@pytest.mark.parametrize(("field", "wrong"), [
    ("version", "other"), ("digest", "0" * 64), ("activation_revision", 2),
])
def test_exact_checks_each_version_coordinate(scene, field, wrong):
    exact = {
        "version": scene.exact.version,
        "digest": scene.exact.digest,
        "activation_revision": scene.exact.activation_revision,
    }
    with composed_client(scene.build(), lambda _: scene.security.first) as client:
        correct = client.get(CONTEXT, params=exact | {"level": "STANDARD"})
        assert correct.status_code == 200
        assert all(correct.json()["exact_reference"][key] == value for key, value in exact.items())
        assert_error(client.get(CONTEXT, params=exact | {field: wrong}), 404, "NOT_FOUND")


@pytest.mark.parametrize("state", ["review_expired", "lifecycle_inactive"])
def test_context_does_not_repeat_previously_valid_state(scene, state):
    reviewed_at = scene.reviews[-1]["created_at"]
    deadline = reviewed_at + timedelta(minutes=1)
    clock = reviewed_at
    proof = SimpleNamespace(verify=lambda claim: (
        ReviewerAuthorization(claim, ReviewDecision.ALLOW, "review-1")
        if claim.reviewed_at == reviewed_at and clock < deadline else None
    ))
    latest = scene.lifecycle.latest(KEY.asset_id)
    with composed_client(scene.build(reviewer_verifier=proof), lambda _: scene.security.first) as client:
        assert client.get(CONTEXT).status_code == 200
        if state == "review_expired":
            clock = deadline
        else:
            scene.lifecycle.append(replace(latest, revision=2, status=LifecycleStatus.INACTIVE))
        assert client.get(CATALOG).json()["items"] == []
        assert_error(client.get(CONTEXT, params={"level": "STANDARD"}), 404, "NOT_FOUND")


@pytest.mark.parametrize(("port", "method"), [
    ("identity_provider", "authenticate"), ("policy_provider", "grant"), ("discovery_scope", "asset_ids"),
])
def test_runtime_authority_unavailable_stays_closed(scene, port, method):
    unavailable = Mock(side_effect=TimeoutError("fixture authority unavailable"))
    with composed_client(scene.build(**{port: SimpleNamespace(**{method: unavailable})}),
                         lambda _: scene.security.first) as client:
        expected = (503, "UNAVAILABLE") if port == "discovery_scope" else (404, "NOT_FOUND")
        assert_error(client.get(CATALOG), *expected)
        assert_error(client.get(CONTEXT), *expected)


def test_enhanced_discover_uses_only_current_sources(scene):
    scene.lifecycle.latest_many = lambda ids: {asset_id: scene.lifecycle.latest(asset_id) for asset_id in ids}
    with composed_client(scene.build(cursor_key=b"x" * 32), lambda _: scene.security.first) as client:
        params = {"query": "Offline orders"}
        response = client.get(CATALOG, params=params)
        assert response.status_code == 200
        assert {item["asset_id"] for item in response.json()["items"]} == {KEY.asset_id}
        scene.mapping.active_associations.assert_called()
        scene.mapping.active_associations.side_effect = A5Error("STORAGE_ERROR")
        assert_error(client.get(CATALOG, params=params), 503, "UNAVAILABLE")


def test_a5_association_path_respects_candidate_scope_and_authority(scene):
    root = scene.assets.assets[KEY.asset_id]
    peer_ref = replace(root.snapshot.ref, object_id="companion-model")
    peer_key = Version(Model(peer_ref.domain, peer_ref.object_id), scene.exact.version)
    current_model = scene.b1.model.side_effect
    current_version = scene.b1.version.side_effect
    root_key = Version(Model(root.snapshot.ref.domain, root.snapshot.ref.object_id), scene.exact.version)
    scene.b1.model.side_effect = lambda key: (
        {"key": peer_key.model, "label": "Fixture companion"} if key == peer_key.model else current_model(key)
    )
    scene.b1.version.side_effect = lambda key, lock=False: (
        dict(current_version(root_key, lock), id=2) if key == peer_key else current_version(key, lock)
    )
    scene.assets.assets[PEER] = replace(root, asset_id=PEER, snapshot=replace(root.snapshot, ref=peer_ref))
    root_event = scene.lifecycle.latest(KEY.asset_id)
    scene.lifecycle.append(replace(root_event, version=replace(
        root_event.version, asset_id=PEER, key=replace(root_event.version.key, ref=peer_ref),
    )))
    source = Endpoint(asset_id=KEY.asset_id, version=scene.exact.version, digest=scene.exact.digest)
    edge = OrdinaryAssociation(kind="RELATED_TO", source=source, target=source.model_copy(update={"asset_id": PEER}))
    scene.mapping.outgoing_associations.side_effect = lambda root_id: (edge,) if root_id == KEY.asset_id else ()
    scene.mapping.get_association.side_effect = lambda edge_id: edge if edge_id == edge.association_id else None
    scene.security.asset_ids_allowed = (KEY.asset_id, PEER)
    with composed_client(scene.build(), lambda _: scene.security.first) as client:
        params = {"level": "STANDARD"}
        visible = client.get(CONTEXT, params=params)
        assert visible.status_code == 200
        assert visible.json()["associations"] == {
            "visibility": "VISIBLE_ONLY", "items": [{"kind": "RELATED_TO", "target_asset_id": PEER}],
        }
        scene.security.asset_ids_allowed = (KEY.asset_id,)
        assert client.get(CONTEXT, params=params).json()["associations"] == {
            "visibility": "VISIBLE_ONLY", "items": [],
        }
        scene.mapping.outgoing_associations.side_effect = A5Error("STORAGE_ERROR")
        unavailable = client.get(CONTEXT, params=params)
        assert unavailable.status_code == 200
        assert unavailable.json()["associations"] == {"visibility": "UNAVAILABLE", "items": []}


@pytest.mark.parametrize(("options", "port"), [
    ({"execution_references": object()}, "execution_references"),
    ({"execution_references": SimpleNamespace(read=lambda *_: None)}, "version_compatibility"),
])
def test_execution_reference_opt_in_requires_existing_exact_proof_port(scene, options, port):
    with pytest.raises(TypeError, match=port):
        scene.build(**options)


def test_execution_context_rechecks_reference_proof_and_authorization(scene):
    dependency = ConsumerDependency("be08.query", "fixture-count", "1" * 64)
    proof = CompatibilityApproval(dependency, scene.version, "fixture-exact-proof")
    lookup = Mock(return_value=proof)
    compatibility = ExactCompatibility(SimpleNamespace(find=lookup))
    reference = Mock(return_value=ExecutionCandidate(scene.version, dependency))
    params = {"level": "EXECUTION_CONTEXT"}
    with composed_client(scene.build(), lambda _: scene.security.first) as client:
        assert client.get(CONTEXT, params=params).json()["execution"]["status"] == "NOT_READY"
    providers = scene.build(execution_references=SimpleNamespace(read=reference), version_compatibility=compatibility)
    with composed_client(providers, lambda _: scene.security.first) as client:
        ready = client.get(CONTEXT, params=params)
        assert ready.status_code == 200
        assert ready.json()["execution"]["status"] == "COMPATIBLE"
        assert ready.json()["execution"]["references"]["compatibility_ref"] == proof.proof_ref
        assert lookup.call_count >= 2
        scene.security.denied.add(("offline-app", "a4.execution.references"))
        reference.reset_mock()
        assert client.get(CONTEXT, params=params).json()["execution"]["status"] == "NOT_READY"
        reference.assert_not_called()
        scene.security.denied.clear()
        lookup.return_value = None
        denied = client.get(CONTEXT, params=params).json()["execution"]
        assert denied["status"] == "NOT_READY" and denied["references"] is None
        lookup.return_value = proof
        reference.return_value = None
        unavailable = client.get(CONTEXT, params=params).json()["execution"]
        assert unavailable["status"] == "NOT_READY" and unavailable["references"] is None
    assert scene.endpoint.requests == []


@pytest.mark.parametrize("dependency", ["mapping", "resource", "runtime"])
def test_execution_context_does_not_use_stale_c2_dependencies(scene, dependency):
    runtime = scene.build()
    query = Query(operation="COUNT", object_item="order", field_item="related")
    fixed = FixedQuery("fixture-count", digest(query.model_dump(mode="json")), (1,))
    reader = C2CountQueries(SimpleNamespace(get_runtime_status=runtime.c2_status), KEY, fixed, query)
    evidence = scene.security.first
    snapshot = reader.describe_context_snapshot(evidence, scene.version)
    assert snapshot is not None
    proof = CompatibilityApproval(snapshot.dependency(), scene.version, "fixture-active-c2")
    options = {
        "execution_references": ExecutionEvidenceReferences(reader, None),
        "version_compatibility": ExactCompatibility(SimpleNamespace(find=lambda *_: proof)),
    }
    with composed_client(scene.build(**options), lambda _: evidence) as client:
        params = {"level": "EXECUTION_CONTEXT"}
        assert client.get(CONTEXT, params=params).json()["execution"]["status"] == "COMPATIBLE"
        if dependency == "mapping":
            scene.mapping.releases.clear()
        elif dependency == "resource":
            scene.c1.resources.clear()
        else:
            scene.runtime.slot.select(None)
        unavailable = client.get(CONTEXT, params=params)
        assert unavailable.status_code == 200
        assert unavailable.json()["execution"]["status"] == "NOT_READY"
        assert unavailable.json()["execution"]["references"] is None
    assert scene.endpoint.requests == []


def test_response_budget_error_keeps_no_store(scene, monkeypatch):
    with composed_client(scene.build(), lambda _: scene.security.first) as client:
        normal = client.get(CONTEXT)
        assert normal.status_code == 200
        monkeypatch.setattr(a4_service, "MAX_RESPONSE_BYTES", len(normal.content) - 1)
        assert_error(client.get(CONTEXT), 503, "RESPONSE_LIMIT")
