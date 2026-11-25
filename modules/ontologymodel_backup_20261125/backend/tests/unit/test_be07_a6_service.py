"""Verify lifecycle transitions, evidence checks and G1 with synthetic stores."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from threading import Barrier, Lock
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef
from cognitive_platform.domains.a_assets.a6_model import CompatibilityProof, ConsumerDependency, LifecycleStatus, ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model, Version
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


ASSET = "a" * 32
ASSET_SCOPE = f"a1/asset/{ASSET}"
MODEL = Model("supply", "orders")
V1 = Version(MODEL, "v1")
V2 = Version(MODEL, "v2")
REF = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
KEY_V1 = ProfessionalVersion(REF, V1.version)
KEY_V2 = ProfessionalVersion(REF, V2.version)
DIGEST = "a" * 64
EVIDENCE = object()
DEPENDENCY = ConsumerDependency("a5.mapping", "orders-map", "rev-1")
REVIEWED_AT = datetime(2026, 11, 20, 8, tzinfo=UTC)
USER = Principal(PrincipalKind.USER, "test-owner")
APP = Principal(PrincipalKind.APPLICATION, "test-app")
CONTEXT = SecurityContext(CallMode.DELEGATED, USER, APP, source="be07-test")


class MemoryRepository:
    def __init__(self):
        self.records = {}
        self.lock = Lock()
        self.wait_before_append = None

    @contextmanager
    def transaction(self, *, readonly=False):
        yield self

    def latest(self, asset_id):
        with self.lock:
            rows = self.records.get(asset_id, ())
            return rows[-1] if rows else None

    def append(self, event):
        if self.wait_before_append is not None:
            self.wait_before_append.wait(timeout=5)
        with self.lock:
            rows = self.records.setdefault(event.version.asset_id, [])
            if event.revision != len(rows) + 1:
                raise AssetError("WRITE_CONFLICT")
            rows.append(event)

    def history(self, asset_id, after_revision, limit):
        with self.lock:
            return tuple(self.records.get(asset_id, ())[after_revision:after_revision + limit])


def package(key):
    return {
        "key": key,
        "digest": DIGEST,
        "technical_status": "CANDIDATE",
        "validation": [
            {"stage": stage, "status": "PASSED", "applicable": True} for stage in range(1, 4)
        ] + [{"stage": 4, "status": "NOT_APPLICABLE", "applicable": False}],
        "reviews": [{"revision": 1, "outcome": "APPROVED", "provenance": "G1", "created_at": REVIEWED_AT}],
        "members": (("synthetic.ttl", b"professional body", DIGEST),),
    }


@pytest.fixture
def reviewer_verifier():
    trusted = {
        ReviewClaim(KEY_V1, DIGEST, 1, REVIEWED_AT): "proof-v1-1",
        ReviewClaim(KEY_V2, DIGEST, 1, REVIEWED_AT): "proof-v2-1",
        ReviewClaim(KEY_V1, DIGEST, 3, REVIEWED_AT): "proof-v1-3",
    }
    verifier = Mock()
    verifier.verify.side_effect = lambda claim: ReviewerAuthorization(
        claim, ReviewDecision.ALLOW, trusted[claim]
    ) if claim in trusted else ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)
    return verifier


@pytest.fixture
def setup(reviewer_verifier):
    repo = MemoryRepository()
    assets, b1, identity, policy, compatibility = (Mock() for _ in range(5))
    asset = assets.get_asset.return_value
    asset.asset_id, asset.snapshot.ref = ASSET, REF
    packages = {V1: package(V1), V2: package(V2)}
    b1.read_package.side_effect = lambda evidence, key: packages[key]
    identity.authenticate.side_effect = lambda evidence: CONTEXT if evidence is EVIDENCE else None
    blocked = set()

    def grant(principal, request):
        scope = frozenset(item for item in request.scope if (principal, request.action, item) not in blocked)
        return Grant(principal, request.action, request.resource, scope) if scope else None

    policy.grant.side_effect = grant
    compatibility.check.side_effect = lambda evidence, dependency, version: CompatibilityProof(
        dependency, version, dependency == DEPENDENCY
    )
    service = LifecycleService(repo, assets, B1LifecycleAdapter(b1, reviewer_verifier=reviewer_verifier),
                               identity_provider=identity, policy_provider=policy, compatibility=compatibility)
    return service, repo, assets, b1, packages, blocked, compatibility


def activate(service, key=KEY_V1, expected=0):
    return service.activate(EVIDENCE, ASSET, key, expected_revision=expected, reason="审核后生效")


def deactivate(service, expected=1):
    return service.deactivate(EVIDENCE, ASSET, expected_revision=expected, reason="停用")


def resolve(service):
    return service.resolve_effective(EVIDENCE, ASSET, dependency=DEPENDENCY)


def test_explicit_activation_deactivation_and_history(setup):
    service, _, _, b1, _, _, compatibility = setup
    assert service.get_lifecycle(EVIDENCE, ASSET) is None
    with pytest.raises(AssetError, match="^ASSET_UNAVAILABLE$"):
        resolve(service)
    with pytest.raises(AssetError, match="^ASSET_UNAVAILABLE$"):
        deactivate(service, expected=0)
    first = activate(service)
    assert first.status is LifecycleStatus.EFFECTIVE
    assert first.version.key == KEY_V1 and first.version.digest == DIGEST and first.version.review_revision == 1
    assert first.version.review_ref == "proof-v1-1"
    assert first.version.lifecycle_revision == first.revision == 1
    assert first.previous_status is None and len(first.request_id) == 32
    assert first.actor.user_digest == sha256(USER.subject.encode()).hexdigest()
    assert first.actor.client_kind == "application" and first.changed_at.tzinfo is not None
    assert resolve(service) == first.version
    compatibility.check.assert_called_once_with(EVIDENCE, DEPENDENCY, first.version)
    second = activate(service, KEY_V2, expected=1)
    assert resolve(service).key == KEY_V2
    assert second.previous_status is LifecycleStatus.EFFECTIVE

    calls = b1.read_package.call_count
    stopped = deactivate(service, expected=2)
    assert stopped.status is LifecycleStatus.INACTIVE and stopped.revision == 3
    assert stopped.previous_status is LifecycleStatus.EFFECTIVE and stopped.version == second.version
    assert service.get_lifecycle(EVIDENCE, ASSET) == stopped
    with pytest.raises(AssetError, match="^ASSET_UNAVAILABLE$"):
        resolve(service)
    assert b1.read_package.call_count == calls
    assert service.history(EVIDENCE, ASSET) == (first, second, stopped)
    assert service.history(EVIDENCE, ASSET, after_revision=1, limit=1) == (second,)

    resumed = activate(service, KEY_V2, expected=3)
    assert resumed.version.lifecycle_revision == 4 and resolve(service) == resumed.version
    assert resumed.previous_status is LifecycleStatus.INACTIVE


@pytest.mark.parametrize(("changes", "code"), (
    ({"reviews": []}, "B1_APPROVAL_REQUIRED"),
    ({"reviews": [{"revision": 1, "outcome": "APPROVED", "provenance": "G1"},
                  {"revision": 2, "outcome": "REJECTED", "provenance": "G1"}]}, "B1_APPROVAL_REQUIRED"),
    ({"reviews": [{"revision": 1, "outcome": "APPROVED", "provenance": "G1"}]}, "REVIEWER_AUTH_UNVERIFIED"),
    ({"validation": [{"stage": 1, "status": "PASSED", "applicable": True}]}, "B1_VALIDATION_REQUIRED"),
    ({"digest": "wrong-digest"}, "INVALID_PROFESSIONAL_EVIDENCE"),
))
def test_technical_or_professional_evidence_blocks_activation(setup, changes, code):
    service, repo, _, _, packages, _, _ = setup
    packages[V1].update(changes)
    with pytest.raises(AssetError, match=f"^{code}$"):
        activate(service)
    assert not repo.records


def test_required_validation_failure_blocks_but_passed_shape_is_allowed(setup):
    service, _, _, _, packages, _, _ = setup
    shape = packages[V1]["validation"][3]
    shape.update(status="NOT_RUN", applicable=True)
    with pytest.raises(AssetError, match="^B1_VALIDATION_REQUIRED$"):
        activate(service)
    shape.update(status="PASSED")
    assert activate(service).status is LifecycleStatus.EFFECTIVE


def test_binding_mismatch_and_non_b1_asset_fail_before_package_read(setup):
    service, repo, assets, b1, _, _, _ = setup
    with pytest.raises(AuthorizationDenied):
        activate(service, replace(KEY_V1, ref=replace(REF, object_id="other-model")))
    other_ref = ProfessionalRef(AssetKind.C1_RESOURCE, "orders")
    assets.get_asset.return_value.snapshot.ref = other_ref
    assert service.get_lifecycle(EVIDENCE, ASSET) is None
    with pytest.raises(AssetError, match="^UNSUPPORTED_ASSET_KIND$"):
        activate(service, ProfessionalVersion(other_ref, "v1"))
    with pytest.raises(AuthorizationDenied):
        activate(service)
    assert not repo.records
    b1.read_package.assert_not_called()


def test_default_deny_and_dual_identity_scope(setup):
    service, repo, assets, b1, _, blocked, _ = setup
    closed = LifecycleService(repo, assets, B1LifecycleAdapter(b1))
    for operation in (activate, deactivate, resolve):
        with pytest.raises(AuthorizationDenied):
            operation(closed)
    with pytest.raises(AuthorizationDenied):
        service.activate(CONTEXT, ASSET, KEY_V1, expected_revision=0, reason="forged")
    blocked.add((APP, "a6.activate", V1.scope()))
    with pytest.raises(AuthorizationDenied):
        activate(service)
    assets.get_asset.assert_not_called()
    b1.read_package.assert_not_called()

    blocked.clear()
    activate(service)
    blocked.update({(USER, "a6.history", ASSET_SCOPE), (APP, "a6.resolve", V1.scope()),
                    (APP, "a6.deactivate", ASSET_SCOPE)})
    with pytest.raises(AuthorizationDenied):
        service.history(EVIDENCE, ASSET)
    with pytest.raises(AuthorizationDenied):
        resolve(service)
    with pytest.raises(AuthorizationDenied):
        deactivate(service)


def test_unproved_or_faulting_compatibility_never_resolves(setup):
    service, _, _, _, _, _, compatibility = setup
    activate(service)
    with pytest.raises(AssetError, match="^VERSION_INCOMPATIBLE$"):
        service.resolve_effective(EVIDENCE, ASSET)
    with pytest.raises(AssetError, match="^VERSION_INCOMPATIBLE$"):
        service.resolve_effective(EVIDENCE, ASSET, dependency={"compatible": True})
    compatibility.check.assert_not_called()
    current = service.get_lifecycle(EVIDENCE, ASSET).version
    compatibility.check.side_effect = (
        None, True, CompatibilityProof(DEPENDENCY, current, False),
        CompatibilityProof(replace(DEPENDENCY, revision="rev-2"), current, True),
        CompatibilityProof(DEPENDENCY, replace(current, digest="b" * 64), True),
        CompatibilityProof(DEPENDENCY, replace(current, lifecycle_revision=99), True),
        TimeoutError("private"),
    )
    for _ in range(7):
        with pytest.raises(AssetError, match="^VERSION_INCOMPATIBLE$"):
            resolve(service)
    assert service.get_lifecycle(EVIDENCE, ASSET).status is LifecycleStatus.EFFECTIVE


def test_latest_review_and_digest_must_match_before_consumption(setup):
    service, _, _, _, packages, _, compatibility = setup
    activate(service)
    approval = packages[V1]["reviews"][0]
    packages[V1]["reviews"].append({**approval, "revision": 2, "outcome": "CHANGES_REQUESTED"})
    with pytest.raises(AssetError, match="^B1_APPROVAL_REQUIRED$"):
        resolve(service)
    packages[V1]["reviews"].append({**approval, "revision": 3})
    with pytest.raises(AssetError, match="^PROFESSIONAL_EVIDENCE_CHANGED$"):
        resolve(service)
    compatibility.check.assert_not_called()
    refreshed = activate(service, expected=1)
    assert refreshed.version.review_revision == 3 and resolve(service) == refreshed.version
    packages[V1]["digest"] = "b" * 64
    with pytest.raises(AssetError, match="^REVIEWER_AUTH_UNVERIFIED$"):
        resolve(service)


@pytest.mark.parametrize("decision", (ReviewDecision.DENY, ReviewDecision.UNKNOWN, ReviewDecision.UNAVAILABLE))
def test_reviewer_decisions_deny_activation_and_new_consumption(setup, reviewer_verifier, decision):
    service, _, _, _, _, _, compatibility = setup
    first = activate(service)
    reviewer_verifier.verify.side_effect = lambda claim: ReviewerAuthorization(claim, decision)
    with pytest.raises(AssetError, match="^REVIEWER_AUTH_UNVERIFIED$"):
        activate(service, expected=1)
    with pytest.raises(AssetError, match="^REVIEWER_AUTH_UNVERIFIED$"):
        resolve(service)
    compatibility.check.assert_not_called()
    assert service.history(EVIDENCE, ASSET) == (first,)
    assert deactivate(service).status is LifecycleStatus.INACTIVE


@pytest.mark.parametrize("changed", (
    {"key": KEY_V2}, {"digest": "b" * 64}, {"revision": 2},
    {"reviewed_at": REVIEWED_AT.replace(year=2025)},
))
def test_reviewer_allow_must_bind_the_exact_review_claim(setup, reviewer_verifier, changed):
    service, repo, _, _, _, _, _ = setup
    reviewer_verifier.verify.side_effect = lambda claim: ReviewerAuthorization(
        replace(claim, **changed), ReviewDecision.ALLOW, "proof-for-another-review"
    )
    with pytest.raises(AssetError, match="^REVIEWER_AUTH_UNVERIFIED$"):
        activate(service)
    assert not repo.records


def test_reviewer_fault_is_redacted_and_evidence_ref_change_denies_consumption(setup, reviewer_verifier):
    service, _, _, _, _, _, _ = setup
    activate(service)
    reviewer_verifier.verify.side_effect = TimeoutError("private reviewer verification failure")
    with pytest.raises(AssetError, match="^REVIEWER_AUTH_UNVERIFIED$") as failure:
        resolve(service)
    assert failure.value.__context__ is None
    reviewer_verifier.verify.side_effect = lambda claim: ReviewerAuthorization(claim, ReviewDecision.ALLOW, "new-proof")
    with pytest.raises(AssetError, match="^PROFESSIONAL_EVIDENCE_CHANGED$"):
        resolve(service)


def test_core_can_store_a_generic_reference_through_an_explicit_test_adapter():
    ref = ProfessionalRef(AssetKind.C1_RESOURCE, "fixture-resource")
    key = ProfessionalVersion(ref, "fixture-revision")
    scope = "fixture/exact-professional-version"
    assets, professional, identity, policy = (Mock() for _ in range(4))
    assets.get_asset.return_value.asset_id = ASSET
    assets.get_asset.return_value.snapshot.ref = ref
    professional.scope.return_value = scope
    professional.read_approval.return_value = (DIGEST, 1, "fixture-proof")
    identity.authenticate.return_value = SecurityContext(CallMode.DIRECT, USER, source="be07-test")
    policy.grant.return_value = Grant(USER, "a6.activate", "a6.lifecycle", frozenset({ASSET_SCOPE, scope}))
    service = LifecycleService(MemoryRepository(), assets, professional, identity_provider=identity, policy_provider=policy)
    request_id = "c" * 32
    event = service.activate(EVIDENCE, ASSET, key, expected_revision=0, reason="fixture", request_id=request_id)
    professional.read_approval.assert_called_once_with(EVIDENCE, key)
    assert event.version.key == key and event.request_id == request_id


def test_package_failure_hides_source_details_and_allows_deactivation(setup):
    service, _, _, b1, _, _, _ = setup
    activate(service)
    b1.read_package.side_effect = B1Error("NOT_FOUND")
    with pytest.raises(AuthorizationDenied, match="^Authorization denied$"):
        resolve(service)
    b1.read_package.side_effect = TimeoutError("private connection detail")
    with pytest.raises(AssetError, match="^SOURCE_UNAVAILABLE$") as failure:
        resolve(service)
    assert failure.value.__context__ is None
    assert deactivate(service).status is LifecycleStatus.INACTIVE


@pytest.mark.parametrize("operation", (deactivate, lambda service: activate(service, KEY_V2, expected=1)))
def test_resolution_rejects_when_lifecycle_changes_during_compatibility_check(setup, operation):
    service, _, _, _, _, _, compatibility = setup
    activate(service)

    def check(evidence, dependency, version):
        operation(service)
        return CompatibilityProof(dependency, version, True)

    compatibility.check.side_effect = check
    with pytest.raises(AssetError, match="^WRITE_CONFLICT$"):
        resolve(service)


def test_stale_and_concurrent_lifecycle_changes_have_one_winner(setup):
    service, repo, _, _, _, _, _ = setup
    repo.wait_before_append = Barrier(2)

    def run(key):
        try:
            return activate(service, key)
        except AssetError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(run, (KEY_V1, KEY_V2)))
    assert results.count("WRITE_CONFLICT") == 1
    assert len(service.history(EVIDENCE, ASSET)) == 1
    with pytest.raises(AssetError, match="^WRITE_CONFLICT$"):
        activate(service)
    with pytest.raises(AssetError, match="^WRITE_CONFLICT$"):
        deactivate(service, expected=0)
