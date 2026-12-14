"""Use the real public application services with synthetic storage and providers."""

from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.unit.test_a5_mapping import Memory
from cognitive_platform.be08_integration import (
    CompatibilityApproval, DependencySnapshot, ExactCompatibility, FixedQuery, IntegrationError,
    IntegrationService, MappingRevision, QueryAuthorization, QueryExecution, ResourceRevision, RuntimeConfiguration,
)
from cognitive_platform.domains.a_assets.a123_model import (
    Actor, Asset, AssetKind, Metadata, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a5_model import A5Error, Anchor, Candidate, ClassItem, RelationStructure, Resource
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.b_cognition.b1_model import Limits, Member, Model, Version, level, package
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


EVIDENCE = object()
USER = Principal(PrincipalKind.USER, "TEST_FIXTURE-user")
APP = Principal(PrincipalKind.APPLICATION, "TEST_FIXTURE-app")
ASSET_ID = "a" * 32
MAPPING_ID = "mapping-fixture"
KEY = Version(Model("supply", "orders"), "v1")
REF = ProfessionalRef(AssetKind.B1_MODEL, KEY.model.model, KEY.model.domain)
PROFESSIONAL_KEY = ProfessionalVersion(REF, KEY.version)
ORDER_IRI = "urn:test:Order"
MEMBER = Member("fixture.ttl", b"@prefix owl: <http://www.w3.org/2002/07/owl#> . <urn:test:Order> a owl:Class .")
DIGEST = package([MEMBER], Limits())[1]
RESOURCE = ResourceRevision("resource-fixture", 4, "source-fixture", 2)
QUERY = FixedQuery("fixture-orders-count", sha256(b"fixture query identity").hexdigest(), (4,))
REVIEWED_AT = datetime(2026, 11, 23, 8)


def repository(store):
    repo = Mock()
    repo.transaction.side_effect = lambda **kwargs: nullcontext(store)
    return repo


@pytest.fixture
def boundary():
    asset_scope = f"a1/asset/{ASSET_ID}"
    mapping_scope = f"a5/mapping/{MAPPING_ID}"
    resource_scope = f"c1/resource/{RESOURCE.resource_id}"
    source_scope = f"c1/source/{RESOURCE.source_id}"
    config_scope = "c2/config/config-fixture"
    query_scope = f"c2/query/{QUERY.query_id}"
    allowed = {
        ("a1.read", "a1.binding"): {REF.scope()},
        ("a123.read", "a123.asset"): {asset_scope},
        ("a6.read", "a6.lifecycle"): {asset_scope},
        ("a6.activate", "a6.lifecycle"): {asset_scope, KEY.scope()},
        ("a6.resolve", "a6.lifecycle"): {asset_scope, KEY.scope()},
        ("a6.deactivate", "a6.lifecycle"): {asset_scope},
        ("b1.read", "b1.version"): {KEY.scope()},
        ("c1.read", "c1.metadata"): {resource_scope, source_scope},
        ("be08.query", "c2.runtime"): {asset_scope, mapping_scope, resource_scope, config_scope, query_scope},
        **{(f"a5.{action}", "a5.mapping"): {mapping_scope, resource_scope}
           for action in ("read", "derive", "create", "revise", "publish", "revoke")},
    }
    blocked = set()
    identity, policy = Mock(), Mock()
    identity.authenticate.side_effect = lambda evidence: (
        SecurityContext(CallMode.DELEGATED, USER, APP, "TEST_FIXTURE") if evidence is EVIDENCE else None)

    def grant(principal, request):
        permitted = frozenset(scope for scope in allowed.get((request.action, request.resource), ())
                              if (principal, request.action, scope) not in blocked)
        return Grant(principal, request.action, request.resource, permitted) if permitted else None

    policy.grant.side_effect = grant
    providers = dict(identity_provider=identity, policy_provider=policy)
    asset_store, b1_store, a6_store, c1_store = (Mock() for _ in range(4))
    asset_store.find.side_effect = lambda ref: ASSET_ID if ref == REF else None
    recorded = datetime.now(UTC)
    asset_store.get.side_effect = lambda asset_id: (Asset(
        ASSET_ID, ProfessionalSnapshot(REF, "Synthetic model", "SEMANTIC_MODEL"), recorded, recorded,
        Actor("test-user"), Metadata("Synthetic model"), Responsibility(SubjectRef("USER", USER.subject)),
    ) if asset_id == ASSET_ID else None)
    assets = AssetService(repository(asset_store), Mock(), **providers)

    b1_store.version.side_effect = lambda key, lock=False: {"id": 1, "digest": DIGEST, "validation": (
        level(1, "PASSED", "packager"), level(2, "PASSED", "rdf"), level(3, "PASSED", "profile"),
        level(4, "NOT_APPLICABLE", "shacl"),
    )} if key == KEY else None
    b1_store.members.return_value = [(MEMBER.name, MEMBER.content, MEMBER.digest)]
    b1_store.browse.return_value = {"entities": ({"iri": ORDER_IRI, "kinds": ("CLASS",)},)}
    b1_store.reviews.return_value = [{"revision": 3, "outcome": "APPROVED", "created_at": REVIEWED_AT}]
    b1 = B1Service(repository(b1_store), **providers)
    reviewer = Mock()
    review_claim = ReviewClaim(PROFESSIONAL_KEY, DIGEST, 3, REVIEWED_AT)
    reviewer.verify.side_effect = lambda claim: (
        ReviewerAuthorization(review_claim, ReviewDecision.ALLOW, "review-3") if claim == review_claim else None)

    proofs = {}
    registry = Mock()
    registry.find.side_effect = lambda evidence, dependency, version: proofs.get(dependency) if evidence is EVIDENCE else None
    compatibility = ExactCompatibility(registry)
    a6_store.latest.return_value = None
    a6_store.append.side_effect = lambda event: setattr(a6_store.latest, "return_value", event)
    approval = B1LifecycleAdapter(b1, reviewer_verifier=reviewer)
    lifecycle = LifecycleService(repository(a6_store), assets, approval,
                                 compatibility=compatibility, **providers)
    event = lifecycle.activate(EVIDENCE, ASSET_ID, PROFESSIONAL_KEY, expected_revision=0, reason="TEST_FIXTURE")

    relational = {"resource_id": RESOURCE.resource_id, "source_id": RESOURCE.source_id, "kind": "RELATIONAL",
                  "revision": RESOURCE.revision, "document_id": None,
                  "location": {"database": "synthetic", "object_name": "orders", "object_type": "TABLE"}}
    c1_store.list_sources.return_value = [{"source_id": RESOURCE.source_id, "kind": "MYSQL",
                                           "revision": RESOURCE.source_revision}]
    c1_store.list_resources.side_effect = lambda ids, source_ids, **filters: (
        [relational.copy()] if ids == (RESOURCE.resource_id,) and source_ids == (RESOURCE.source_id,) else [])
    c1_store.list_origins.return_value = []
    c1 = C1Service(repository(c1_store), **providers)
    structure = Mock()
    structure.read.return_value = RelationStructure(RESOURCE.source_id, RESOURCE.source_revision, RESOURCE.resource_id,
                                                    RESOURCE.revision, "synthetic", "orders", (("id", "integer"),))
    a5_store = Memory()
    a5 = A5Service(a5_store, b1=b1, c1=c1, structure=structure,
                   publication_version=EffectiveVersions(assets, lifecycle, approval).resolve, **providers)
    mapping = a5.create(EVIDENCE, MAPPING_ID, Candidate(
        name="Synthetic mapping", kind="RELATIONAL",
        b1=Anchor(domain=KEY.model.domain, model=KEY.model.model, version=KEY.version, digest=DIGEST),
        resources=(Resource(resource_id=RESOURCE.resource_id, source_id=RESOURCE.source_id,
                            revision=RESOURCE.revision, source_revision=RESOURCE.source_revision),),
        items=(ClassItem(item_id="orders", iri=ORDER_IRI, resource_id=RESOURCE.resource_id,
                         keys=("id",), template="urn:test:order/{id}"),),
    ))
    release = a5.publish(EVIDENCE, MAPPING_ID, mapping.revision, expected_generation=0)
    binding = MappingRevision(MAPPING_ID, mapping.revision, (KEY.model.domain, KEY.model.model, KEY.version, DIGEST),
                              mapping.structure_digest, (RESOURCE,), release.approval_ref)
    config = RuntimeConfiguration("config-fixture", "rev-1", "c" * 64, "validation-1", True, binding,
                                  QUERY.query_id, QUERY.digest)
    frozen = DependencySnapshot(event.version, config)
    proofs[frozen.dependency()] = CompatibilityApproval(frozen.dependency(), event.version, "compatibility-1")

    writer, availability, authorizer, queries = Mock(), Mock(), Mock(), Mock()
    writer.append.side_effect = lambda record: record.call_id
    availability.is_available.side_effect = lambda evidence, resource: evidence is EVIDENCE and resource == RESOURCE
    access = AccessControl(identity, policy)

    def authorize(evidence, request, dependency, **_):
        return QueryAuthorization(access.authorize(evidence, request), dependency, "authorization-1", "test-scope")

    authorizer.authorize.side_effect = authorize
    queries.describe.return_value = config
    queries.execute.side_effect = lambda evidence, snapshot, grant, **_: QueryExecution(
        snapshot.dependency(), config, grant.proof_ref, QUERY.expected)
    service = IntegrationService(assets, lifecycle, a5, query=QUERY, writer=writer, compatibility=compatibility,
                                 availability=availability, authorizer=authorizer, queries=queries)
    return SimpleNamespace(service=service, a6_store=a6_store, lifecycle=lifecycle, b1_store=b1_store,
                           reviewer=reviewer, c1_store=c1_store, structure=structure, relational=relational,
                           a5=a5, a5_store=a5_store, candidate=mapping.candidate, blocked=blocked,
                           registry=registry, queries=queries, writer=writer,
                           snapshot=frozen)


def run(boundary, evidence=EVIDENCE, mapping_id=MAPPING_ID):
    return boundary.service.execute(evidence, ASSET_ID, mapping_id)


def test_exact_public_chain_reads_b1_reviews_c1_scope_and_a6_compatibility(boundary):
    result = run(boundary)
    assert result.snapshot == boundary.snapshot
    assert result.counts == (4,)
    boundary.queries.execute.assert_called_once()
    boundary.registry.find.assert_called_with(EVIDENCE, result.snapshot.dependency(), result.snapshot.asset)
    assert boundary.registry.find.call_count == 4  # BE-08 and real A6, before and after query.
    boundary.reviewer.verify.assert_called_with(ReviewClaim(PROFESSIONAL_KEY, DIGEST, 3, REVIEWED_AT))
    assert boundary.c1_store.list_resources.call_args.args == ((RESOURCE.resource_id,), (RESOURCE.source_id,))
    record = boundary.writer.append.call_args.args[0]
    assert record.call_id == result.evidence_id and record.status == "SUCCEEDED"
    assert "@prefix" not in repr(record) and "synthetic" not in repr(record)


@pytest.mark.parametrize(("principal", "action", "scope"), [
    (USER, "a123.read", f"a1/asset/{ASSET_ID}"), (APP, "a6.read", f"a1/asset/{ASSET_ID}"),
    (APP, "a6.resolve", KEY.scope()), (APP, "b1.read", KEY.scope()),
    (APP, "a5.derive", f"c1/resource/{RESOURCE.resource_id}"),
    (USER, "c1.read", f"c1/source/{RESOURCE.source_id}"),
    (APP, "be08.query", f"c1/resource/{RESOURCE.resource_id}"),
])
def test_scope_for_either_identity_is_mandatory_at_each_boundary(boundary, principal, action, scope):
    boundary.blocked.add((principal, action, scope))
    with pytest.raises(IntegrationError, match="^AUTHORIZATION_DENIED$"):
        run(boundary)
    boundary.queries.execute.assert_not_called()
    assert boundary.writer.append.call_args.args[0].status == "DENIED"


def test_untrusted_identity_and_unpublished_mapping_fail_before_execution(boundary):
    with pytest.raises(IntegrationError, match="^AUTHORIZATION_DENIED$"):
        run(boundary, object())
    boundary.a5_store.releases.clear()
    with pytest.raises(IntegrationError, match="^MAPPING_NOT_PUBLISHED$"):
        run(boundary)
    boundary.queries.execute.assert_not_called()


@pytest.mark.parametrize(("change", "code"), [
    ("review-provenance", "REVIEWER_AUTH_UNVERIFIED"), ("rejected-review", "PROFESSIONAL_EVIDENCE_CHANGED"),
    ("resource-revision", "DEPENDENCY_CHANGED"), ("structure", "DEPENDENCY_CHANGED"),
    ("mapping-advance", "CONFIGURATION_UNAVAILABLE"), ("asset-advance", "DEPENDENCY_MISMATCH"),
])
def test_stale_or_unverified_versions_deny_real_service_chain(boundary, change, code):
    if change == "review-provenance":
        boundary.b1_store.reviews.return_value[0]["provenance"] = "G1"
        boundary.reviewer.verify.side_effect = None
        boundary.reviewer.verify.return_value = None
    elif change == "rejected-review":
        boundary.b1_store.reviews.return_value.append({"revision": 4, "outcome": "REJECTED", "created_at": REVIEWED_AT})
    elif change == "resource-revision":
        boundary.relational["revision"] += 1
    elif change == "structure":
        relation = boundary.structure.read.return_value
        boundary.structure.read.return_value = replace(relation, columns=(*relation.columns, ("other", "string")))
    elif change == "mapping-advance":
        draft = boundary.a5.revise(EVIDENCE, MAPPING_ID, boundary.candidate, expected_revision=1)
        boundary.a5.publish(EVIDENCE, MAPPING_ID, draft.revision, expected_generation=1)
    else:
        lifecycle = boundary.a6_store.latest.return_value
        key = replace(lifecycle.version.key, version="v2")
        boundary.a6_store.latest.return_value = replace(lifecycle, revision=2, version=replace(
            lifecycle.version, lifecycle_revision=2, key=key))
    with pytest.raises(IntegrationError, match=f"^{code}$"):
        run(boundary)
    boundary.queries.execute.assert_not_called()


def test_saved_draft_keeps_be08_compatible_with_the_formal_release(boundary):
    draft = boundary.a5.revise(EVIDENCE, MAPPING_ID, boundary.candidate, expected_revision=1)
    assert draft.revision == 2
    assert run(boundary).snapshot == boundary.snapshot
    boundary.queries.execute.assert_called_once()


@pytest.mark.parametrize(("condition", "code"), [
    ("revoked", "MAPPING_REVOKED"), ("read-error", "DEPENDENCY_UNAVAILABLE"),
    ("republished", "CONFIGURATION_UNAVAILABLE"),
])
def test_be08_rejects_an_unavailable_or_replaced_release(boundary, monkeypatch, condition, code):
    if condition in ("revoked", "republished"):
        revoked = boundary.a5.revoke(EVIDENCE, MAPPING_ID, expected_generation=1)
        if condition == "republished":
            boundary.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=revoked.generation)
    else:
        monkeypatch.setattr(boundary.a5_store, "get_formal_revision", Mock(side_effect=A5Error("STORAGE_ERROR")))
    with pytest.raises(IntegrationError, match=f"^{code}$"):
        run(boundary)
    boundary.queries.execute.assert_not_called()


def test_deactivation_during_query_withholds_aggregate(boundary):
    execute = boundary.queries.execute.side_effect

    def becomes_inactive(*args, **kwargs):
        boundary.lifecycle.deactivate(EVIDENCE, ASSET_ID, expected_revision=1, reason="TEST_FIXTURE")
        return execute(*args, **kwargs)

    boundary.queries.execute.side_effect = becomes_inactive
    with pytest.raises(IntegrationError, match="^ASSET_UNAVAILABLE$"):
        run(boundary)
    record = boundary.writer.append.call_args.args[0]
    assert record.status == "DENIED" and record.result_digest is None
    boundary.queries.execute.assert_called_once()


def test_delegated_scope_revoked_during_query_withholds_aggregate(boundary):
    execute = boundary.queries.execute.side_effect

    def revokes_scope(*args, **kwargs):
        boundary.blocked.add((APP, "be08.query", f"c1/resource/{RESOURCE.resource_id}"))
        return execute(*args, **kwargs)

    boundary.queries.execute.side_effect = revokes_scope
    with pytest.raises(IntegrationError, match="^AUTHORIZATION_DENIED$"):
        run(boundary)
    record = boundary.writer.append.call_args.args[0]
    assert record.status == "DENIED" and record.result_digest is None
    boundary.queries.execute.assert_called_once()


def test_manual_ddl_owns_one_evidence_table_without_cross_module_foreign_keys():
    root = Path(__file__).resolve().parents[3]
    path = root / "scripts/migrations/be08/001_create_be08_runtime_evidence.sql"
    ddl = path.read_text(encoding="utf-8")
    assert ddl.count("CREATE TABLE ") == 1 and "CREATE TABLE be08_runtime_evidence (" in ddl
    assert "PRIMARY KEY (call_id)" in ddl and "FOREIGN KEY" not in ddl
    assert "SUCCEEDED" in ddl and "DENIED" in ddl and "FAILED" in ddl
