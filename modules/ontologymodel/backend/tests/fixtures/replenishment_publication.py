"""Publish synthetic replenishment through B1/A1/A6/A5 with private in-memory stores."""

from datetime import UTC, datetime
from types import SimpleNamespace

from backend.tests.unit.test_a5_mapping import C1Store, Memory
from backend.tests.unit.test_b1_semantics import _MemoryStore
from backend.tests.unit.test_be06_a123_service import MemoryRepository as AssetStore
from backend.tests.unit.test_be07_a6_service import MemoryRepository as LifecycleStore
from cognitive_platform.domains.a_assets.a123_model import AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.a_assets.be11_professional import EffectiveVersions
from cognitive_platform.domains.b_cognition.b1_model import Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_dependencies import PublicDependencies
from cognitive_platform.domains.c_resources.c2_model import RuntimeKey


class ReviewStore(_MemoryStore):
    def review(self, stored_id, outcome, actors):
        result = super().review(stored_id, outcome, actors)
        result["created_at"] = datetime.now(UTC)
        return result


def publish(observation, evidence, owner, identities, policy):
    """Use real application services; the caller supplies a disposable authority."""
    candidate = observation.derivation.snapshot.candidate
    anchor = candidate.b1
    model = Model(anchor.domain, anchor.model)
    version = Version(model, anchor.version)
    providers = dict(identity_provider=identities, policy_provider=policy)
    b1 = B1Service(ReviewStore(), **providers)
    b1.register(evidence, model, "Synthetic replenishment")
    package = b1.import_package(evidence, version, tuple(Member(name, content)
                                                        for name, content, _ in observation.derivation.members))
    assert package["digest"] == anchor.digest
    b1.record_review(evidence, version, "APPROVED")
    package = b1.read_package(evidence, version)
    review = package["reviews"][-1]

    def verify(claim):
        assert (claim.digest, claim.revision, claim.reviewed_at) == (anchor.digest, review["revision"], review["created_at"])
        return ReviewerAuthorization(claim, ReviewDecision.ALLOW, "fixture-review")

    approval = B1LifecycleAdapter(b1, reviewer_verifier=SimpleNamespace(verify=verify))
    assets = AssetService(AssetStore(), ProfessionalSources(b1=b1, c1=None, a5=None),
                          directory=SimpleNamespace(eligible=lambda e, subject: e is evidence and subject == owner), **providers)
    ref = ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)
    asset_id = assets.register_asset(evidence, ref, responsibility=Responsibility(owner))
    lifecycle = LifecycleService(LifecycleStore(), assets, approval, **providers)
    event = lifecycle.activate(evidence, asset_id, ProfessionalVersion(ref, version.version), expected_revision=0,
                               reason="Synthetic isolated publication", expected_digest=anchor.digest)
    assert event.version.asset_id == asset_id and event.version.review_revision == review["revision"]
    relations = {r.resource_id: r for r in observation.derivation.relations}
    resource_store = C1Store(relations)
    source = observation.connection
    resource_store.sources[source.source_id].update(host=source.host, port=source.port, credential_ref=source.credential_ref)
    c1 = C1Service(resource_store, **providers)
    mapping = A5Service(Memory(), b1=b1, c1=c1, structure=SimpleNamespace(read=lambda _, r: relations[r.resource_id]),
                        publication_version=EffectiveVersions(assets, lifecycle, approval).resolve, **providers)
    key = RuntimeKey(asset_id=asset_id, mapping_id=observation.dependencies.key.mapping_id)
    draft = mapping.create(evidence, key.mapping_id, candidate)
    assert mapping.get_formal_revision(evidence, key.mapping_id) is None
    release = mapping.publish(evidence, key.mapping_id, draft.revision, expected_generation=0, expected_asset_id=asset_id)
    assert release.status == "PUBLISHED" and release.revision == draft.revision
    dependencies = PublicDependencies(a5=mapping, b1=b1, c1=c1, a6=lifecycle, approvals=approval,
                                      readiness=SimpleNamespace(resource=lambda *_: "fixture-ready"))
    observed = dependencies.observe(evidence, key)
    return SimpleNamespace(observation=observed, dependencies=dependencies, assets=assets, lifecycle=lifecycle,
                           b1=b1, approval=approval, event=event, mapping=mapping, release=release)
