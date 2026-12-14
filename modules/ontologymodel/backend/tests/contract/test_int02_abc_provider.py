from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pytest

from backend.tests.fixtures.int02_provider import DEPENDENCY, KEY, S1, OfflineScene, no_connection
from cognitive_platform import abc_provider
from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a4_model import ContextQuery, ContextReference, ExactReference
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.a_assets.be13_professional import B3Approval
from cognitive_platform.domains.b_cognition.b2_model import Key, Snapshot, Term
from cognitive_platform.domains.b_cognition.b3_model import Experience, snapshot
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_model import AuditReceipt, C2Error, Query, QueryRequest
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.poc.int02.verify_abc_provider import offline_host


@pytest.fixture
def scene():
    return OfflineScene()


def test_real_constructor_is_lazy_and_exports_only_consumers(scene):
    providers = abc_provider.build_abc_providers(**scene.ports)
    assert isinstance(providers, abc_provider.AbcProviders)
    assert isinstance(providers.a4._service, A4Service)
    assert isinstance(providers.c2_query._service, C2Service)
    assert providers.c2_status.__self__ is providers.c2_query._service
    assert not hasattr(providers.a4, "refresh_projection")
    assert not hasattr(providers.c2_query, "activate_runtime_config")
    assert not hasattr(providers.c2_query, "export_candidate")


@pytest.mark.parametrize("latest_review_approved", [True, False])
def test_actual_abc_assembly_enforces_formal_publication(scene, latest_review_approved):
    mappings = []

    def capture(*args, **kwargs):
        service = A5Service(*args, **kwargs)
        mappings.append(service)
        return service

    with patch.object(abc_provider, "A5Service", side_effect=capture):
        providers = scene.build()
    a5, = mappings
    evidence = scene.security.first
    before = a5.get_formal_revision(evidence, KEY.mapping_id)
    base = a5.get(evidence, KEY.mapping_id, revision=before.revision)
    draft = a5.revise(evidence, KEY.mapping_id, base.candidate, expected_revision=before.revision)
    if latest_review_approved:
        after = a5.publish(evidence, KEY.mapping_id, draft.revision, expected_generation=before.generation)
        assert (after.revision, after.generation) == (draft.revision, before.generation + 1)
    else:
        scene.reviews.append({"revision": 2, "outcome": "REJECTED", "created_at": datetime.now(UTC)})
        with pytest.raises(AuthorizationDenied):
            a5.publish(evidence, KEY.mapping_id, draft.revision, expected_generation=before.generation)
        assert a5.get_formal_revision(evidence, KEY.mapping_id) == before
        assert providers.c2_status(evidence, KEY).status == "INVALIDATED"


@pytest.mark.parametrize(("option", "value", "error"), [
    ("identity_provider", None, TypeError), ("policy_provider", object(), TypeError),
    ("scope_authority", None, TypeError), ("confirmation_authority", None, TypeError),
    ("audit_port", object(), TypeError), ("connections", {}, TypeError), ("c2_limits", {}, TypeError),
    ("cursor_key", b"too-short", ValueError),
    ("b3", abc_provider.B3Dependencies(no_connection, Mock(), Mock()), ValueError),
])
def test_invalid_required_or_combined_dependencies_fail_before_io(scene, option, value, error):
    with pytest.raises(error, match=option):
        abc_provider.build_abc_providers(**(scene.ports | {option: value}))


def test_factory_and_requests_do_not_share_authenticated_identity(scene):
    providers = scene.build()
    other = OfflineScene()
    other_providers = other.build()
    evidence = scene.security.first
    request = AccessRequest("a4.discover", "a4.catalog", frozenset({"a4/catalog/consumer"}))
    assert providers.authorize(evidence, request) == request
    with pytest.raises(AuthorizationDenied):
        other_providers.authorize(evidence, request)
    with pytest.raises(AuthorizationDenied):
        providers.authorize(other.security.first, request)
    assert providers.resolve_effective(evidence, KEY.asset_id, dependency=DEPENDENCY) == scene.version
    package = providers.a4.get_context_bundle(evidence, ContextQuery(
        (ContextReference(KEY.asset_id, scene.exact),),
    ))["contents"][0]["professional"]["definition"]
    assert (package["professional_type"], package["version"], package["digest"]) == (
        "B1", scene.exact.version, scene.exact.digest,
    )
    with pytest.raises(AssetError, match="VERSION_INCOMPATIBLE"):
        scene.build(version_compatibility=None).resolve_effective(evidence, KEY.asset_id, dependency=DEPENDENCY)


def test_a4_default_and_request_scoped_exact_read(scene):
    # Runner disables dotenv discovery before this legacy app is imported.
    from cognitive_platform.main import app

    path = f"/api/a4/assets/{KEY.asset_id}/context"
    params = dict(version=scene.exact.version, digest=scene.exact.digest, activation_revision=1)
    with TestClient(app) as client:
        assert client.get("/api/a4/assets").status_code == 503
        assert client.get(path, params=params).status_code == 503
    evidence = scene.security.first
    with TestClient(offline_host(scene.build(), lambda: evidence)) as client:
        assert client.get("/api/a4/assets").json()["items"][0]["asset_id"] == KEY.asset_id
        response = client.get(path, params=params)
        assert response.status_code == 200 and response.json()["level"] == "SUMMARY"
        assert response.json()["asset"]["asset_id"] == KEY.asset_id
        assert all(response.json()["exact_reference"][key] == value for key, value in params.items())
        assert client.get(path, params={**params, "version": "draft"}).status_code == 404
        evidence = scene.security.hidden
        assert client.get("/api/a4/assets", headers={"X-User": "first"}).json()["items"] == []
        assert client.get(path, params=params).status_code == 404


@pytest.mark.parametrize("withdrawal", ["review", "lifecycle"])
def test_a4_hides_withdrawn_formal_version(scene, withdrawal):
    providers = scene.build()
    evidence = scene.security.first
    assert providers.a4.get_context(evidence, KEY.asset_id, exact=scene.exact)["level"] == "SUMMARY"
    if withdrawal == "review":
        scene.reviews.append({"revision": 2, "outcome": "REJECTED", "created_at": datetime.now(UTC)})
    else:
        latest = scene.lifecycle.latest(KEY.asset_id)
        scene.lifecycle.append(replace(latest, revision=2, status=LifecycleStatus.INACTIVE))
    assert providers.a4.discover(evidence)["items"] == []
    with pytest.raises(AuthorizationDenied):
        providers.a4.get_context(evidence, KEY.asset_id, exact=scene.exact)


def test_one_hop_scoped_results_and_authorized_empty(scene):
    scene.check_queries(scene.build())


def test_published_class_iri_reaches_existing_c2_query_provider(scene):
    providers = scene.build()
    evidence = scene.security.first
    item, = providers.a4.get_context_bundle(
        evidence, ContextQuery((ContextReference(KEY.asset_id, scene.exact),)),
    )["contents"]
    iri, = (row["unit"]["iri"] for row in item["professional"]["local_structure"] if "CLASS" in row["unit"]["kinds"])
    exact = replace(scene.exact, iri=iri, semantic_kind="CLASS")
    exact_item, = providers.a4.get_context_bundle(
        evidence, ContextQuery((ContextReference(KEY.asset_id, exact),)),
    )["contents"]
    assert exact_item["professional"]["definition"]["unit"]["iri"] == iri

    # KEY is the trusted fixture's binding selection. The query item comes from its published A5 revision.
    authority = {"identity_provider": scene.security, "policy_provider": scene.security}
    c1 = C1Service(scene.c1, **authority)
    a5 = A5Service(scene.mapping, b1=providers.models, c1=c1, structure=scene.ports["structure_reader"], **authority)
    release = a5.get_effective_revision(evidence, KEY.mapping_id)
    snapshot = a5.derivation_input(evidence, KEY.mapping_id, revision=release.revision).snapshot
    class_item, = (row for row in snapshot.candidate.items if row.kind == "CLASS" and row.iri == iri)
    anchor = snapshot.candidate.b1
    assert (anchor.version, anchor.digest) == (exact.version, exact.digest)
    resource = next(ref for ref in snapshot.candidate.resources if ref.resource_id == class_item.resource_id)
    assert c1.get_resource(evidence, resource.resource_id, source_ids=(resource.source_id,))["revision"] == resource.revision

    status = providers.c2_status(evidence, KEY)
    assert status.status == "ACTIVE" and status.dependencies.mapping_revision == release.revision
    assert status.dependencies.lifecycle_revision == exact.activation_revision
    request = QueryRequest(config=status.ref, call_id="issue-390-query-proof",
                           query=Query(object_item=class_item.item_id, operation="COUNT"))
    result = providers.c2_query.execute_semantic_query(evidence, request)
    assert result.rows[0]["count"].value == "1"
    assert result.call_id == request.call_id and result.config.ref == request.config
    scope = scene.security.resolve(evidence, scene.security.authenticate(evidence), request)
    assert result.scope_ref == scope.scope_ref
    sparql, = scene.endpoint.requests
    assert f"?subject a <{iri}>" in sparql and f"VALUES ?subject {{ <{S1}> }}" in sparql
    scene.security.ranges.clear()
    with pytest.raises(C2Error, match="QUERY_DENIED"):
        providers.c2_query.execute_semantic_query(evidence, request)
    assert scene.endpoint.requests == [sparql]


@pytest.mark.parametrize(("fault", "error"), [
    ("missing", "QUERY_DENIED"), ("expired", "QUERY_DENIED"), ("wrong-request", "QUERY_DENIED"),
    ("unbound-target", "SCOPE_UNENFORCEABLE"), ("no-proof", "SCOPE_UNENFORCEABLE"),
    ("bad-config", "CONFIG_NOT_FOUND"), ("inactive", "CONFIG_NOT_ACTIVE"),
    ("bad-audit", "AUDIT_UNAVAILABLE"),
])
def test_c2_rejects_before_sending_to_ontop(scene, fault, error):
    providers = scene.build()
    evidence = scene.security.first
    request = scene.request("offline-fault", subject=S1)
    if fault == "bad-config":
        request = scene.request("offline-fault", ref=scene.status.ref.model_copy(update={"digest": "0" * 64}))
    elif fault == "inactive":
        scene.runtime.slot.select(None)
    elif fault == "no-proof":
        binding = scene.status.binding.model_copy(update={"scope_proof_ref": None})
        scene.runtime.slot.save(scene.status.model_copy(update={"binding": binding}))
    elif fault == "bad-audit":
        scene.security.ranges.clear()
        scene.audit.record.side_effect = lambda _, event: AuditReceipt(
            ref="offline-audit", event=event.model_copy(update={"kind": "WRONG"}),
        )
    else:
        scope = scene.security.resolve(evidence, scene.security.authenticate(evidence), request)
        altered = {
            "missing": None,
            "expired": replace(scope, expires_at=datetime.now(UTC) - timedelta(seconds=1)),
            "wrong-request": replace(scope, request=scene.request("wrong-call")),
            "unbound-target": replace(scope, objects=()),
        }
        scene.security.resolve = lambda *_: altered[fault]
    with pytest.raises(C2Error, match=f"^{error}$"):
        providers.c2_query.execute_semantic_query(evidence, request)
    assert scene.endpoint.requests == []


def test_c2_rejects_untrusted_identity_and_revocation_at_return(scene):
    providers = scene.build()
    request = scene.request("offline-revoke")
    with pytest.raises(AuthorizationDenied):
        providers.c2_query.execute_semantic_query(object(), request)
    assert scene.endpoint.requests == []
    scene.endpoint.after_query = scene.security.ranges.clear
    with pytest.raises(C2Error, match="^QUERY_DENIED$"):
        providers.c2_query.execute_semantic_query(scene.security.first, request)
    assert len(scene.endpoint.requests) == 1


@pytest.mark.parametrize("with_b3", [False, True])
def test_optional_professional_reads_use_only_the_effective_revision(scene, with_b3):
    b2_id, b3_id = "b" * 32, "c" * 32
    term = Term(name="Official term", definition="Effective meaning", domain="supply")
    b2_key = Key(kind="TERM", object_id="offline-term")
    term_row = Snapshot(b2_key, 1, "b" * 64, term)
    draft = Snapshot(b2_key, 2, "d" * 64, term.model_copy(update={"name": "Draft term"}))
    knowledge = Experience(name="Official experience", definition="Effective experience", domain="supply",
                           summary="Summary", limitations=("Limited",), sources=("Fixture",),
                           background=("Background",), insights=("Insights",), applicability=("Applies",))
    b3_row = snapshot("B3.1", "offline-knowledge", 1, "c" * 64, knowledge)
    b2_store = Mock()
    b2_store.transaction.side_effect = lambda **_: nullcontext(b2_store)
    b2_store.get.side_effect = lambda key, revision: term_row if revision == 1 else draft
    b3_store = Mock()
    b3_store.transaction.side_effect = lambda **_: nullcontext(b3_store)
    b3_store.get.return_value = b3_row
    for asset_id, ref, checksum in (
        (b2_id, ProfessionalRef(AssetKind.B2_TERM, b2_key.object_id), term_row.digest),
        (b3_id, ProfessionalRef(AssetKind.B31_EXPERIENCE, b3_row.object_id), b3_row.digest),
    ):
        parent = scene.assets.assets[KEY.asset_id]
        scene.assets.assets[asset_id] = replace(parent, asset_id=asset_id, snapshot=replace(parent.snapshot, ref=ref))
        event = scene.lifecycle.latest(KEY.asset_id)
        version = replace(event.version, asset_id=asset_id, key=ProfessionalVersion(ref, "1"), digest=checksum)
        scene.lifecycle.append(replace(event, version=version))
    scene.security.asset_ids_allowed += (b2_id, b3_id)
    b2_reviews = SimpleNamespace(read_approval=lambda evidence, ref: B2Approval(ref, 1, "review-1"))
    b3_reviews = SimpleNamespace(read=lambda evidence, ref: B3Approval(ref, 1, "review-1"))
    b3_options = abc_provider.B3Dependencies(no_connection, Mock(), b3_reviews) if with_b3 else None
    with (patch.object(abc_provider, "B2Repository", return_value=b2_store),
          patch.object(abc_provider, "B3Repository", return_value=SimpleNamespace(for_kind=lambda kind: b3_store))):
        providers = scene.build(b2=abc_provider.B2Dependencies(no_connection, b2_reviews), b3=b3_options)
    evidence = scene.security.first
    definitions = [(b2_id, term_row.digest, term.name)]
    if with_b3:
        definitions.append((b3_id, b3_row.digest, knowledge.name))
    for asset_id, checksum, definition in definitions:
        exact = ExactReference("1", checksum, 1)
        context = providers.a4.get_context_bundle(evidence, ContextQuery((ContextReference(asset_id, exact),)))
        assert context["contents"][0]["professional"]["definition"]["name"] == definition
    with pytest.raises(AuthorizationDenied):
        providers.a4.get_context(evidence, b2_id, exact=ExactReference("2", draft.digest, 1))
    scene.security.denied.add(("first", "b2.read"))
    with pytest.raises(AuthorizationDenied):
        providers.a4.get_context(evidence, b2_id, exact=ExactReference("1", term_row.digest, 1))
    b3_exact = ExactReference("1", b3_row.digest, 1)
    if with_b3:
        scene.security.denied.add(("first", "b3.read"))
    with pytest.raises(AuthorizationDenied):
        providers.a4.get_context(evidence, b3_id, exact=b3_exact)
