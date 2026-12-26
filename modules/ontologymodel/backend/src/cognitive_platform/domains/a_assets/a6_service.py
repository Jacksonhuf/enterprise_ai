"""Manage the current lifecycle of A1 assets through professional adapters.

Professional checks run outside the A6 write transaction. Only A6 state is
protected by its revision check and append transaction.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
import re
from typing import Protocol
from uuid import uuid4

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import Actor, Asset, AssetError, AssetKind, B3_TYPES, ProfessionalRef, text
from .a6_model import (
    AssetVersion, CompatibilityProof, ConsumerDependency, LifecycleEvent, LifecycleStatus, ProfessionalVersion,
)


class AssetReader(Protocol):
    def get_asset(self, evidence: object, asset_id: str) -> Asset: ...


class ProfessionalEvidenceReader(Protocol):
    def scope(self, key: ProfessionalVersion) -> str: ...

    def read_approval(self, evidence: object, key: ProfessionalVersion) -> tuple[str, int, str]: ...


class CompatibilityChecker(Protocol):
    def check(
        self, evidence: object, dependency: ConsumerDependency, version: AssetVersion,
    ) -> CompatibilityProof | None: ...


@dataclass(frozen=True)
class ReviewClaim:
    key: ProfessionalVersion
    digest: str
    revision: int
    reviewed_at: datetime


class ReviewDecision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    UNKNOWN = "UNKNOWN"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class ReviewerAuthorization:
    claim: ReviewClaim
    decision: ReviewDecision
    evidence_ref: str | None = None


class ReviewerAuthorizationVerifier(Protocol):
    """A6-side requirement for a trusted lookup of authorization at review time."""

    def verify(self, claim: ReviewClaim) -> ReviewerAuthorization: ...


class _AuthorizedIdentity:
    def __init__(self, provider):
        self._provider = provider
        self.context = None

    def authenticate(self, evidence):
        self.context = self._provider.authenticate(evidence) if self._provider is not None else None
        return self.context


def _actor(context):
    try:
        user = sha256(context.user.subject.encode("utf-8")).hexdigest()
        if context.client is None:
            return Actor(user)
        return Actor(user, context.client.kind.value, sha256(context.client.subject.encode("utf-8")).hexdigest())
    except UnicodeError:
        raise AuthorizationDenied() from None


def _revision(value):
    return type(value) is int and 0 <= value < 2**64 - 1


def _request_id(value):
    if value is None:
        return uuid4().hex
    if type(value) is not str or re.fullmatch(r"[a-f0-9]{32}", value) is None:
        raise AssetError("INVALID_INPUT")
    return value


def _validation_passed(levels):
    if type(levels) not in (list, tuple) or len(levels) != 4 or not all(type(level) is dict for level in levels):
        return False
    return all(level.get("stage") == stage and (
        (level.get("applicable") is True and level.get("status") == "PASSED")
        or (stage == 4 and level.get("applicable") is False and level.get("status") == "NOT_APPLICABLE")
    ) for stage, level in enumerate(levels, 1))


class B1LifecycleAdapter:
    def __init__(self, packages, *, reviewer_verifier: ReviewerAuthorizationVerifier | None = None):
        self._packages = packages
        self._reviewer_verifier = reviewer_verifier

    @staticmethod
    def _package_key(key):
        from cognitive_platform.domains.b_cognition.b1_model import Model, Version

        if type(key) is not ProfessionalVersion or type(key.ref) is not ProfessionalRef:
            raise AuthorizationDenied()
        key.ref.validate()
        if key.ref.kind is not AssetKind.B1_MODEL:
            raise AssetError("UNSUPPORTED_ASSET_KIND")
        package_key = Version(Model(key.ref.domain, key.ref.object_id), key.version)
        if not package_key.valid():
            raise AuthorizationDenied()
        return package_key

    def scope(self, key):
        return self._package_key(key).scope()

    def read_approval(self, evidence, key):
        from cognitive_platform.domains.b_cognition.b1_model import B1Error

        package_key = self._package_key(key)
        failure = None
        try:
            package = self._packages.read_package(evidence, package_key)
        except AuthorizationDenied:
            failure = AuthorizationDenied()
        except B1Error as error:
            failure = AuthorizationDenied() if error.code == "NOT_FOUND" else AssetError("SOURCE_UNAVAILABLE")
        except Exception:
            failure = AssetError("SOURCE_UNAVAILABLE")
        if failure is not None:
            raise failure
        if type(package) is not dict or package.get("key") != package_key:
            raise AuthorizationDenied()
        digest = package.get("digest")
        if type(digest) is not str or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
            raise AssetError("INVALID_PROFESSIONAL_EVIDENCE")
        if not _validation_passed(package.get("validation")):
            raise AssetError("B1_VALIDATION_REQUIRED")
        reviews = package.get("reviews")
        if type(reviews) not in (tuple, list) or not reviews or type(reviews[-1]) is not dict:
            raise AssetError("B1_APPROVAL_REQUIRED")
        latest = reviews[-1]  # B1 returns immutable review records in revision order.
        revision = latest.get("revision")
        if latest.get("outcome") != "APPROVED" or not _revision(revision) or revision == 0:
            raise AssetError("B1_APPROVAL_REQUIRED")
        reviewed_at = latest.get("created_at")
        if type(reviewed_at) is not datetime:
            raise AssetError("REVIEWER_AUTH_UNVERIFIED")
        claim = ReviewClaim(key, digest, revision, reviewed_at)
        try:
            proof = self._reviewer_verifier.verify(claim) if self._reviewer_verifier is not None else None
        except Exception:
            proof = None
        if (type(proof) is not ReviewerAuthorization or proof.decision is not ReviewDecision.ALLOW
                or type(proof.claim) is not ReviewClaim or proof.claim != claim
                or type(proof.evidence_ref) is not str
                or re.fullmatch(r"[A-Za-z0-9._-]{1,128}", proof.evidence_ref) is None):
            raise AssetError("REVIEWER_AUTH_UNVERIFIED")
        return digest, revision, proof.evidence_ref


class LifecycleService:
    def __init__(self, repository, assets: AssetReader, professional: ProfessionalEvidenceReader, *,
                 identity_provider=None, policy_provider=None, compatibility: CompatibilityChecker | None = None,
                 projection_changed=None):
        self._repository = repository
        self._assets = assets
        self._professional = professional
        self._identity = identity_provider
        self._policy = policy_provider
        self._compatibility = compatibility
        self._projection_changed = projection_changed

    def _authorize(self, evidence, action, asset_id, *professional_scopes, resource="a6.lifecycle"):
        if type(asset_id) is not str or re.fullmatch(r"[a-f0-9]{32}", asset_id) is None:
            raise AuthorizationDenied()
        scopes = frozenset((f"a1/asset/{asset_id}", *professional_scopes))
        identity = _AuthorizedIdentity(self._identity)
        AccessControl(identity, self._policy).authorize(
            evidence, AccessRequest(action, resource, scopes),
        )
        return identity.context

    def _binding(self, evidence, asset_id):
        failure = None
        try:
            asset = self._assets.get_asset(evidence, asset_id)
        except AuthorizationDenied:
            failure = AuthorizationDenied()
        except AssetError as error:
            failure = AuthorizationDenied() if error.code == "NOT_FOUND" else AssetError("SOURCE_UNAVAILABLE")
        except Exception:
            failure = AssetError("SOURCE_UNAVAILABLE")
        if failure is not None:
            raise failure
        if asset.asset_id != asset_id or type(asset.snapshot.ref) is not ProfessionalRef:
            raise AuthorizationDenied()
        return asset.snapshot.ref

    @staticmethod
    def _current(store, asset_id, expected_revision):
        current = store.latest(asset_id)
        if (current.revision if current is not None else 0) != expected_revision:
            raise AssetError("WRITE_CONFLICT")
        return current

    def activate(self, evidence, asset_id, key, *, expected_revision, reason, request_id=None, expected_digest=None):
        scope = self._professional.scope(key)
        context = self._authorize(evidence, "a6.activate", asset_id, scope)
        reason = text(reason, 512)
        request_id = _request_id(request_id)
        if not _revision(expected_revision):
            raise AssetError("INVALID_REVISION")
        if self._binding(evidence, asset_id) != key.ref:
            raise AuthorizationDenied()
        digest, review_revision, review_ref = self._professional.read_approval(evidence, key)
        if expected_digest is not None and digest != expected_digest:
            raise AssetError("PROFESSIONAL_EVIDENCE_CHANGED")
        if key.ref.kind in B3_TYPES:
            validate = getattr(self._professional, "validate_activation", None)
            if validate is None:
                raise AuthorizationDenied()
            validate(evidence, key, digest)
        actor = _actor(context)
        with self._repository.transaction() as store:
            current = self._current(store, asset_id, expected_revision)
            revision = expected_revision + 1
            version = AssetVersion(asset_id, revision, key, digest, review_revision, review_ref)
            previous_status = current.status if current is not None else None
            event = LifecycleEvent(revision, version, LifecycleStatus.EFFECTIVE, previous_status,
                                   actor, datetime.now(UTC), reason, request_id)
            store.append(event)
        if self._projection_changed is not None:
            self._projection_changed(asset_id)
        return event

    def deactivate(self, evidence, asset_id, *, expected_revision, reason, request_id=None):
        context = self._authorize(evidence, "a6.deactivate", asset_id)
        reason = text(reason, 512)
        request_id = _request_id(request_id)
        if not _revision(expected_revision):
            raise AssetError("INVALID_REVISION")
        ref = self._binding(evidence, asset_id)
        actor = _actor(context)
        with self._repository.transaction() as store:
            current = self._current(store, asset_id, expected_revision)
            if current is None or current.status is not LifecycleStatus.EFFECTIVE:
                raise AssetError("ASSET_UNAVAILABLE")
            if current.version.key.ref != ref:
                raise AuthorizationDenied()
            event = LifecycleEvent(expected_revision + 1, current.version, LifecycleStatus.INACTIVE, current.status,
                                   actor, datetime.now(UTC), reason, request_id)
            store.append(event)
        if self._projection_changed is not None:
            self._projection_changed(asset_id)
        return event

    def get_lifecycle(self, evidence, asset_id):
        self._authorize(evidence, "a6.read", asset_id)
        self._binding(evidence, asset_id)
        return self._latest(asset_id)

    def get_lifecycles(self, evidence, asset_ids):
        """Read a bounded authorized set. The consumer validates event-to-asset bindings."""
        if type(asset_ids) is not tuple or len(asset_ids) > 32:
            raise AssetError("INVALID_INPUT")
        selected = []
        for asset_id in dict.fromkeys(asset_ids):
            try:
                self._authorize(evidence, "a6.read", asset_id)
                self._authorize(evidence, "a123.read", asset_id, resource="a123.asset")
            except AuthorizationDenied:
                continue
            selected.append(asset_id)
        if not selected:
            return {}
        with self._repository.transaction(readonly=True) as store:
            return store.latest_many(tuple(selected))

    def history(self, evidence, asset_id, *, after_revision=0, limit=50):
        self._authorize(evidence, "a6.history", asset_id)
        if not _revision(after_revision) or type(limit) is not int or not 1 <= limit <= 100:
            raise AssetError("INVALID_INPUT")
        self._binding(evidence, asset_id)
        with self._repository.transaction(readonly=True) as store:
            return store.history(asset_id, after_revision, limit)

    def _latest(self, asset_id):
        with self._repository.transaction(readonly=True) as store:
            return store.latest(asset_id)

    def resolve_effective(self, evidence, asset_id, *, dependency=None):
        self._authorize(evidence, "a6.resolve", asset_id)
        ref = self._binding(evidence, asset_id)
        current = self._latest(asset_id)
        if current is None or current.status is not LifecycleStatus.EFFECTIVE:
            raise AssetError("ASSET_UNAVAILABLE")
        version = current.version
        if ref != version.key.ref:
            raise AuthorizationDenied()
        self._authorize(evidence, "a6.resolve", asset_id, self._professional.scope(version.key))
        approval = self._professional.read_approval(evidence, version.key)
        if approval != (version.digest, version.review_revision, version.review_ref):
            raise AssetError("PROFESSIONAL_EVIDENCE_CHANGED")
        if type(dependency) is not ConsumerDependency or not dependency.valid() or self._compatibility is None:
            raise AssetError("VERSION_INCOMPATIBLE")
        try:
            proof = self._compatibility.check(evidence, dependency, version)
        except Exception:
            proof = None
        if (type(proof) is not CompatibilityProof or proof.compatible is not True
                or type(proof.dependency) is not ConsumerDependency or proof.dependency != dependency
                or type(proof.version) is not AssetVersion or proof.version != version):
            raise AssetError("VERSION_INCOMPATIBLE")
        if self._latest(asset_id) != current:
            raise AssetError("WRITE_CONFLICT")
        return version
