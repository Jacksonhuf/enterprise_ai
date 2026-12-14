from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.tests.unit.test_a5_mapping import APP, EVIDENCE, USER, B1Store, Identity, Memory, fixture
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from cognitive_platform.domains.a_assets.a123_model import (
    AssetKind, ProfessionalRef, ProfessionalSnapshot, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a5_model import A5Error, GraphImport, candidate_digest
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.b_cognition.b1_model import level
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext


MAPPING_ID = "gate-fixture"
REVIEWED_AT = datetime(2026, 11, 23, tzinfo=UTC)


def publication_fixture(repository=None, *, alternate=False):
    store = repository if repository is not None else Memory()
    b1_store = B1Store()
    if alternate:
        b1_store.anchor = b1_store.anchor.model_copy(update={
            "domain": "fleet", "model": "maintenance", "version": "7.1.0",
        })
    anchor = b1_store.anchor
    ref = ProfessionalRef(AssetKind.B1_MODEL, anchor.model, anchor.domain)
    key = ProfessionalVersion(ref, anchor.version)
    identity = Identity()
    a5, _, c1, structure, policy, candidates = fixture(
        store, b1_store=b1_store, identity=identity, publication_version=lambda evidence, ref: effective.resolve(evidence, ref),
    )
    validation = [level(number, "PASSED", "fixture") for number in (1, 2, 3)]
    validation.append(level(4, "NOT_APPLICABLE", "fixture"))
    original_version = b1_store.version

    def validated_version(version, lock=False):
        row = original_version(version, lock=lock)
        return {**row, "validation": tuple(validation)} if row is not None else None

    b1_store.version = validated_version
    reviews = [{"revision": 1, "outcome": "APPROVED", "created_at": REVIEWED_AT}]
    b1_store.reviews = lambda _: reviews
    claim = ReviewClaim(key, anchor.digest, 1, REVIEWED_AT)
    reviewer = Mock()
    reviewer.verify.return_value = ReviewerAuthorization(claim, ReviewDecision.ALLOW, "fixture-review-1")
    providers = dict(identity_provider=identity, policy_provider=policy)
    asset_store = AssetStore()
    sources = Mock()
    sources.read.return_value = ProfessionalSnapshot(ref, "Fixture model", "SEMANTIC_MODEL")
    assets = AssetService(asset_store, sources, directory=Mock(eligible=Mock(return_value=True)), **providers)
    asset_id = assets.register_asset(EVIDENCE, ref, responsibility=Responsibility(SubjectRef("USER", USER.subject)))
    approval = B1LifecycleAdapter(B1Service(b1_store, **providers), reviewer_verifier=reviewer)
    lifecycle_store = LifecycleStore()
    lifecycle = LifecycleService(lifecycle_store, assets, approval, **providers)
    lifecycle.activate(EVIDENCE, asset_id, key, expected_revision=0, reason="TEST_FIXTURE")
    effective = EffectiveVersions(assets, lifecycle, approval)
    return SimpleNamespace(a5=a5, store=store, candidates=candidates, reviews=reviews, reviewer=reviewer, claim=claim,
                           validation=validation, assets=asset_store, asset_id=asset_id, lifecycle=lifecycle,
                           events=lifecycle_store.records[asset_id], b1=b1_store, c1=c1, structure=structure,
                           policy=policy, identity=identity)


@pytest.mark.parametrize("alternate", [False, True])
def test_exact_authorized_snapshot_publishes(alternate):
    setup = publication_fixture(alternate=alternate)
    base = setup.candidates["B" if alternate else "A"]
    snapshot = setup.a5.create(EVIDENCE, MAPPING_ID, base)
    digest = candidate_digest(base)
    assert setup.store.get_formal_revision(MAPPING_ID) is None
    release = setup.a5.publish(EVIDENCE, MAPPING_ID, snapshot.revision, expected_generation=0,
                               expected_candidate_digest=digest, expected_asset_id=setup.asset_id)
    assert (release.revision, release.generation, release.status) == (1, 1, "PUBLISHED")
    assert setup.a5.get_formal_revision(EVIDENCE, MAPPING_ID) == release
    assert setup.reviewer.verify.call_args.args == (setup.claim,)


@pytest.mark.parametrize("fault", [
    "no-binding", "wrong-binding", "no-a6-event", "inactive", "no-review", "rejected", "changes-requested",
    "technical-failure", "verifier-denies", "verifier-missing", "wrong-claim", "changed-proof", "read-failure",
    "no-port", "direct", "user-denied", "app-denied", "upstream-denied",
])
def test_missing_or_untrusted_authority_leaves_first_publication_absent(fault, monkeypatch):
    setup = publication_fixture()
    base = setup.candidates["A"]
    setup.a5.create(EVIDENCE, MAPPING_ID, base)
    if fault == "no-binding":
        setup.assets.assets.clear()
    elif fault == "wrong-binding":
        monkeypatch.setattr(setup.assets, "find", lambda _: "f" * 32)
    elif fault == "no-a6-event":
        setup.events.clear()
    elif fault == "inactive":
        setup.lifecycle.deactivate(EVIDENCE, setup.asset_id, expected_revision=1, reason="TEST_FIXTURE")
    elif fault == "no-review":
        setup.reviews.clear()
    elif fault in ("rejected", "changes-requested"):
        setup.reviews.append({"revision": 2, "outcome": fault.upper().replace("-", "_"), "created_at": REVIEWED_AT})
    elif fault == "technical-failure":
        setup.validation[2] = level(3, "FAILED", "fixture")
    elif fault == "verifier-denies":
        setup.reviewer.verify.return_value = ReviewerAuthorization(setup.claim, ReviewDecision.DENY)
    elif fault == "verifier-missing":
        setup.reviewer.verify.return_value = None
    elif fault == "wrong-claim":
        setup.reviewer.verify.return_value = ReviewerAuthorization(
            replace(setup.claim, digest="0" * 64), ReviewDecision.ALLOW, "fixture-review-1",
        )
    elif fault == "changed-proof":
        setup.reviews.append({"revision": 2, "outcome": "APPROVED", "created_at": REVIEWED_AT})
        setup.reviewer.verify.return_value = ReviewerAuthorization(
            replace(setup.claim, revision=2), ReviewDecision.ALLOW, "fixture-review-2",
        )
    elif fault == "read-failure":
        monkeypatch.setattr(setup.assets, "find", Mock(side_effect=RuntimeError("private detail")))
    elif fault == "no-port":
        monkeypatch.setattr(setup.a5, "_publication_version", None)
    elif fault == "direct":
        monkeypatch.setattr(setup.identity, "authenticate", lambda _: SecurityContext(CallMode.DIRECT, USER, source="fixture"))
    elif fault == "upstream-denied":
        setup.policy.denied.add((APP, "a6.read", f"a1/asset/{setup.asset_id}"))
    else:
        setup.policy.denied.add((USER if fault == "user-denied" else APP, "a5.publish",
                                 f"c1/resource/{base.resources[0].resource_id}"))

    with pytest.raises(AuthorizationDenied) as failure:
        setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0)
    assert "private detail" not in str(failure.value)
    assert setup.store.get_formal_revision(MAPPING_ID) is None
    assert setup.a5.validate(EVIDENCE, MAPPING_ID, base) == ()
    draft = setup.a5.revise(EVIDENCE, MAPPING_ID, base, expected_revision=1)
    assert setup.a5.get(EVIDENCE, MAPPING_ID, revision=2) == draft


@pytest.mark.parametrize("changed", ["version", "digest"])
def test_another_effective_b1_version_or_digest_cannot_publish_old_snapshot(changed):
    setup = publication_fixture()
    setup.a5.create(EVIDENCE, MAPPING_ID, setup.candidates["A"])
    original = setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0)
    draft = setup.a5.revise(EVIDENCE, MAPPING_ID, setup.candidates["A"], expected_revision=1)
    old_digest = candidate_digest(setup.store.get(MAPPING_ID, 1).candidate)
    setup.b1.anchor = setup.b1.anchor.model_copy(update={changed: "7.3.0" if changed == "version" else "f" * 64})
    key = replace(setup.claim.key, version=setup.b1.anchor.version)
    claim = replace(setup.claim, key=key, digest=setup.b1.anchor.digest)
    setup.reviewer.verify.return_value = ReviewerAuthorization(claim, ReviewDecision.ALLOW, "fixture-other-review")
    setup.lifecycle.activate(EVIDENCE, setup.asset_id, key, expected_revision=1, reason="TEST_FIXTURE")
    with pytest.raises(A5Error, match="^B1_VERSION_MISMATCH$"):
        setup.a5.publish(EVIDENCE, MAPPING_ID, draft.revision, expected_generation=1)
    assert setup.a5.get_formal_revision(EVIDENCE, MAPPING_ID) == original
    assert candidate_digest(setup.store.get(MAPPING_ID, 1).candidate) == old_digest


@pytest.mark.parametrize("drift", ["deactivation", "new-effective-event", "new-review", "lost-permission"])
def test_dependency_change_mid_publish_prevents_cas(drift, monkeypatch):
    setup = publication_fixture()
    base = setup.candidates["A"]
    setup.a5.create(EVIDENCE, MAPPING_ID, base)
    before = setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0)
    setup.a5.revise(EVIDENCE, MAPPING_ID, base, expected_revision=1)
    read_structure = setup.structure.read

    def change_after_inspection(evidence, ref):
        result = read_structure(evidence, ref)
        if ref == base.resources[-1]:
            if drift == "deactivation":
                setup.lifecycle.deactivate(evidence, setup.asset_id, expected_revision=1, reason="TEST_FIXTURE")
            elif drift == "new-effective-event":
                setup.lifecycle.activate(evidence, setup.asset_id, setup.claim.key, expected_revision=1,
                                         reason="TEST_FIXTURE")
            elif drift == "new-review":
                setup.reviews.append({"revision": 2, "outcome": "REJECTED", "created_at": REVIEWED_AT})
            else:
                setup.policy.denied.add((APP, "a5.publish", f"a5/mapping/{MAPPING_ID}"))
        return result

    monkeypatch.setattr(setup.structure, "read", change_after_inspection)
    update = Mock(wraps=setup.store.set_formal_revision)
    monkeypatch.setattr(setup.store, "set_formal_revision", update)
    expected = A5Error if drift == "new-effective-event" else AuthorizationDenied
    with pytest.raises(expected) as failure:
        setup.a5.publish(EVIDENCE, MAPPING_ID, 2, expected_generation=1)
    if expected is A5Error:
        assert failure.value.code == "WRITE_CONFLICT"
    update.assert_not_called()
    assert setup.a5.get_formal_revision(EVIDENCE, MAPPING_ID) == before
    assert setup.store.get(MAPPING_ID, 1).candidate == base


def test_wrong_mapping_revision_digest_asset_and_structure_leave_pointer_untouched():
    setup = publication_fixture()
    base = setup.candidates["A"]
    snapshot = setup.a5.create(EVIDENCE, MAPPING_ID, base)
    with pytest.raises(A5Error, match="^NOT_FOUND$"):
        setup.a5.publish(EVIDENCE, MAPPING_ID, 2, expected_generation=0)
    with pytest.raises(AuthorizationDenied):
        setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0, expected_candidate_digest="f" * 64)
    with pytest.raises(AuthorizationDenied):
        setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0, expected_asset_id="f" * 32)
    assert setup.store.get_formal_revision(MAPPING_ID) is None
    before = setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0)
    draft = setup.a5.revise(EVIDENCE, MAPPING_ID, base, expected_revision=snapshot.revision)
    ref = base.resources[0].resource_id
    row = setup.structure.rows[ref]
    setup.structure.rows[ref] = replace(row, columns=(*row.columns, ("drift", "string")))
    with pytest.raises(A5Error, match="^C1_STRUCTURE_MISMATCH$"):
        setup.a5.publish(EVIDENCE, MAPPING_ID, draft.revision, expected_generation=1)
    assert setup.a5.get_formal_revision(EVIDENCE, MAPPING_ID) == before
    assert setup.store.get(MAPPING_ID, 1) == snapshot


def test_unexpected_structure_read_failure_is_redacted_before_cas(monkeypatch):
    setup = publication_fixture()
    setup.a5.create(EVIDENCE, MAPPING_ID, setup.candidates["A"])
    monkeypatch.setattr(setup.structure, "read", Mock(side_effect=RuntimeError("private detail")))
    with pytest.raises(A5Error, match="^STORAGE_ERROR$"):
        setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0)
    assert setup.store.get_formal_revision(MAPPING_ID) is None


def test_property_graph_uses_the_same_b1_publication_gate():
    setup = publication_fixture()
    base = setup.candidates["A"]
    ref = base.resources[0]
    setup.c1.sources[ref.source_id]["kind"] = "NEO4J"
    setup.c1.resources[ref.resource_id].update(kind="GRAPH", location={"database": "fixture"})
    graph = base.model_copy(update={"kind": "PROPERTY_GRAPH", "items": (), "associations": (), "resources": (ref,),
                                    "graph_import": GraphImport(source_manifest="fixture", fingerprint="f" * 64,
                                                                format_version="v1", compatibility="UNVERIFIED")})
    setup.a5.create(EVIDENCE, MAPPING_ID, graph)
    release = setup.a5.publish(EVIDENCE, MAPPING_ID, 1, expected_generation=0)
    setup.a5.revise(EVIDENCE, MAPPING_ID, graph, expected_revision=1)
    setup.reviews.clear()
    with pytest.raises(AuthorizationDenied):
        setup.a5.publish(EVIDENCE, MAPPING_ID, 2, expected_generation=1)
    assert setup.a5.get_formal_revision(EVIDENCE, MAPPING_ID) == release
