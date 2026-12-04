"""Initialize and read back one reviewed B1 asset through public domain services.

The seed plan and service sequence are adapted from PR #377 (a3e8253, e9065e6).
The trusted caller supplies identity, policy, approval and repository adapters.
"""

import argparse
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Protocol
from uuid import UUID

from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, ProfessionalRef, Responsibility, SubjectRef
from cognitive_platform.domains.a_assets.a123_service import AssetService, ResponsibilityDirectory
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import IdentityProvider, PolicyProvider
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


TTL = Path(__file__).resolve().parents[2] / "backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
TTL_SHA256 = "e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3"
PACKAGE_DIGEST = "333c8911637024e63d5c36f4e29a01f37a42bdb3085dd47d1acb28357677ac76"
MODEL = Model("abc-val", "supply-chain")
VERSION = Version(MODEL, "1.1.0")
REFERENCE = ProfessionalRef(AssetKind.B1_MODEL, MODEL.model, MODEL.domain)
PROFESSIONAL_VERSION = ProfessionalVersion(REFERENCE, VERSION.version)
WRITE_ACTIONS = ("b1.register", "b1.import", "b1.review", "a1.register", "a6.activate")
CHECK = "seed.check"
APPLY = "seed.apply"
APPROVAL_REF = re.compile(r"[A-Za-z0-9._-]{1,128}")


class SeedError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class SeedTarget:
    instance_id: UUID
    host: str = "127.0.0.1"
    port: int = 3306
    database: str = "abc_issue_fix_meta"

    def __post_init__(self):
        if (type(self.instance_id) is not UUID or self.instance_id.int == 0
                or (self.host, self.port, self.database) != ("127.0.0.1", 3306, "abc_issue_fix_meta")):
            raise SeedError("TARGET_NOT_ISOLATED")


@dataclass(frozen=True)
class SeedRequest:
    target: SeedTarget
    tenant: str
    operator: str
    application: str
    owner: SubjectRef
    label: str = "ABC-VAL supply chain"
    scope: str = REFERENCE.scope()
    version: ProfessionalVersion = PROFESSIONAL_VERSION
    digest: str = PACKAGE_DIGEST
    ttl_sha256: str = TTL_SHA256

    def __post_init__(self):
        identifiers = (self.tenant, self.operator, self.application)
        if (type(self.target) is not SeedTarget or type(self.owner) is not SubjectRef
                or not all(isinstance(value, str) and APPROVAL_REF.fullmatch(value) for value in identifiers)
                or not isinstance(self.label, str) or not self.label or self.label != self.label.strip()
                or len(self.label) > 160
                or (self.scope, self.version, self.digest, self.ttl_sha256)
                != (REFERENCE.scope(), PROFESSIONAL_VERSION, PACKAGE_DIGEST, TTL_SHA256)):
            raise SeedError("INVALID_ASSET_SPEC")
        self.owner.scope()


@dataclass(frozen=True)
class SeedApproval:
    reference: str = field(repr=False)
    request: SeedRequest
    actions: frozenset[str]
    valid_from: datetime
    expires_at: datetime
    revoked: bool


class ApprovalSource(Protocol):
    def read(self, reference: str) -> SeedApproval | None: ...

    def verify_review(self, reference: str, claim: ReviewClaim) -> ReviewerAuthorization | None: ...


class EvidenceSource(StrEnum):
    OFFLINE_FIXTURE = "OFFLINE_FIXTURE"
    MYSQL_TEST = "MYSQL_TEST"


@dataclass(frozen=True)
class Repositories:
    b1: object
    assets: object
    lifecycle: object


class SeedStorage(Protocol):
    target: SeedTarget
    evidence_source: EvidenceSource

    def readers(self) -> Repositories: ...

    def writers(self, assert_exclusive: Callable[[], None]) -> Repositories: ...

    def exclusive(self) -> AbstractContextManager[Callable[[], None]]: ...


class _RunApproval:
    def __init__(self, source, reference, request, identity, tenant_for, evidence, clock):
        self.source = source
        self.reference = reference
        self.request = request
        self.identity = identity
        self.tenant_for = tenant_for
        self.evidence = evidence
        self.clock = clock

    def require(self, *actions):
        spec = self.request
        try:
            context = self.identity.authenticate(self.evidence)
            tenant = self.tenant_for(self.evidence)
        except Exception:
            raise SeedError("IDENTITY_UNVERIFIED") from None
        if (type(context) is not SecurityContext or context.mode is not CallMode.DELEGATED
                or context.user != Principal(PrincipalKind.USER, spec.operator)
                or context.client != Principal(PrincipalKind.APPLICATION, spec.application)
                or tenant != spec.tenant):
            raise SeedError("IDENTITY_UNVERIFIED")
        try:
            approval = self.source.read(self.reference)
        except Exception:
            raise SeedError("APPROVAL_SOURCE_UNAVAILABLE") from None
        now = self.clock()
        if (type(approval) is not SeedApproval or approval.reference != self.reference
                or type(approval.request) is not SeedRequest or approval.request != spec or approval.revoked is not False
                or not all(type(value) is datetime and value.utcoffset() is not None
                           for value in (approval.valid_from, approval.expires_at, now))
                or not approval.valid_from <= now < approval.expires_at
                or type(approval.actions) is not frozenset or not approval.actions.issuperset(actions)):
            raise SeedError("APPROVAL_DENIED")

    def verify(self, claim):
        try:
            self.require("b1.review")
            if claim.key == self.request.version and claim.digest == self.request.digest:
                proof = self.source.verify_review(self.reference, claim)
                if (type(proof) is ReviewerAuthorization and proof.claim == claim
                        and proof.decision is ReviewDecision.ALLOW and proof.evidence_ref == self.reference):
                    return proof
        except Exception:
            pass
        return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)


@dataclass(frozen=True)
class _Snapshot:
    actions: tuple[str, ...]
    asset_id: str | None
    activation_revision: int | None


def _member():
    try:
        # Normalize only the repository's pinned sample before passing its bytes to B1.
        content = TTL.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        raise SeedError("TTL_INPUT_UNAVAILABLE") from None
    if sha256(content).hexdigest() != TTL_SHA256:
        raise SeedError("TTL_DIGEST_MISMATCH")
    return Member(TTL.name, content)


class MinimumAssetSeeder:
    def __init__(self, request: SeedRequest, *, approval_reference: str, evidence: object,
                 identity_provider: IdentityProvider, policy_provider: PolicyProvider,
                 tenant_for: Callable[[object], str | None], directory: ResponsibilityDirectory,
                 approvals: ApprovalSource, storage: SeedStorage, clock=lambda: datetime.now(UTC)):
        if not isinstance(approval_reference, str) or not APPROVAL_REF.fullmatch(approval_reference):
            raise SeedError("APPROVAL_EVIDENCE_REQUIRED")
        if storage.target != request.target or type(storage.evidence_source) is not EvidenceSource:
            raise SeedError("TARGET_NOT_ISOLATED")
        self.request = request
        self.storage = storage
        self.evidence = evidence
        self.approval = _RunApproval(approvals, approval_reference, request, identity_provider, tenant_for, evidence, clock)
        self.providers = {"identity_provider": identity_provider, "policy_provider": policy_provider}
        self.directory = directory

    def _services(self, repositories):
        b1 = B1Service(repositories.b1, **self.providers)
        assets = AssetService(repositories.assets, ProfessionalSources(b1=b1, c1=None, a5=None),
                              directory=self.directory, **self.providers)
        approval = B1LifecycleAdapter(b1, reviewer_verifier=self.approval)
        lifecycle = LifecycleService(repositories.lifecycle, assets, approval, **self.providers)
        return b1, assets, lifecycle, approval

    def _snapshot(self, readers, member):
        b1, assets, lifecycle, approval = readers
        models = b1.catalog(self.evidence, (MODEL,))
        if models and models != [{"key": MODEL, "label": self.request.label}]:
            raise SeedError("B1_MODEL_CONFLICT")
        model_exists = bool(models)
        package_exists = reviewed = False
        if model_exists:
            versions = b1.list_versions(self.evidence, MODEL)
            if versions["next_after"] is not None or any(version != VERSION.version for version in versions["versions"]):
                raise SeedError("B1_VERSION_CONFLICT")
            package_exists = bool(versions["versions"])
        if package_exists:
            package = b1.read_package(self.evidence, VERSION)
            if (package["key"] != VERSION or package["digest"] != PACKAGE_DIGEST
                    or tuple(package["members"]) != ((member.name, member.content, TTL_SHA256),)):
                raise SeedError("B1_PACKAGE_CONFLICT")
            validation = [(level["stage"], level["applicable"], level["status"]) for level in package["validation"]]
            if (validation[:3] != [(stage, True, "PASSED") for stage in (1, 2, 3)]
                    or validation[3:] not in ([(4, True, "PASSED")], [(4, False, "NOT_APPLICABLE")])):
                raise SeedError("B1_VALIDATION_REQUIRED")
            reviewed = bool(package["reviews"])
            if reviewed:
                if len(package["reviews"]) != 1 or package["reviews"][0]["revision"] != 1:
                    raise SeedError("B1_REVIEW_CONFLICT")
                approval.read_approval(self.evidence, PROFESSIONAL_VERSION)

        asset_id = assets.find_by_professional_ref(self.evidence, REFERENCE)
        revision = None
        if asset_id is not None:
            asset = assets.get_asset(self.evidence, asset_id)
            if (not reviewed or asset.snapshot.ref != REFERENCE or asset.snapshot.technical_type != "SEMANTIC_MODEL"
                    or asset.metadata.name != self.request.label or asset.responsibility.owner != self.request.owner):
                raise SeedError("A1_ASSET_CONFLICT")
            event = lifecycle.get_lifecycle(self.evidence, asset_id)
            if event is not None:
                selected = event.version
                if (event.status is not LifecycleStatus.EFFECTIVE or selected.asset_id != asset_id
                        or selected.lifecycle_revision != event.revision
                        or (selected.key, selected.digest, selected.review_revision, selected.review_ref)
                        != (PROFESSIONAL_VERSION, PACKAGE_DIGEST, 1, self.approval.reference)):
                    raise SeedError("A6_LIFECYCLE_CONFLICT")
                revision = selected.lifecycle_revision

        completed = (model_exists, package_exists, reviewed, asset_id is not None, revision is not None)
        actions = tuple(action for action, done in zip(WRITE_ACTIONS, completed, strict=True) if not done)
        return _Snapshot(actions, asset_id, revision)

    def _receipt(self, snapshot, status, applied=()):
        return {
            "status": status, "applied": applied, "next_actions": snapshot.actions,
            "asset_id": snapshot.asset_id, "professional_ref": REFERENCE.scope(),
            "version": VERSION.version, "digest": PACKAGE_DIGEST, "ttl_sha256": TTL_SHA256,
            "activation_revision": snapshot.activation_revision,
            "effective_status": "EFFECTIVE" if snapshot.activation_revision is not None else "NOT_EFFECTIVE",
            "tenant": self.request.tenant, "database": self.request.target.database,
            "evidence_source": self.storage.evidence_source.value,
        }

    def check(self):
        self.approval.require(CHECK)
        member = _member()
        snapshot = self._snapshot(self._services(self.storage.readers()), member)
        self.approval.require(CHECK)
        return self._receipt(snapshot, "READY" if snapshot.actions else "ALREADY_READY")

    def apply(self):
        self.approval.require(APPLY, CHECK)
        member = _member()
        with self.storage.exclusive() as assert_exclusive:
            readers = self._services(self.storage.readers())
            snapshot = self._snapshot(readers, member)
            actions = snapshot.actions
            self.approval.require(APPLY, CHECK, *actions)
            if not actions:
                assert_exclusive()
                return self._receipt(snapshot, "ALREADY_READY")

            active_action = actions[0]

            def guard_write():
                self.approval.require(APPLY, CHECK, active_action)
                assert_exclusive()

            b1, assets, lifecycle, _ = self._services(self.storage.writers(guard_write))

            def activate(asset_id):
                request_id = sha256(f"{asset_id}:{PACKAGE_DIGEST}:{self.approval.reference}".encode()).hexdigest()[:32]
                lifecycle.activate(self.evidence, asset_id, PROFESSIONAL_VERSION, expected_revision=0,
                                   reason="Approved minimum B1 asset seed", request_id=request_id)

            steps = {
                "b1.register": lambda _: b1.register(self.evidence, MODEL, self.request.label),
                "b1.import": lambda _: b1.import_package(self.evidence, VERSION, (member,)),
                "b1.review": lambda _: b1.record_review(self.evidence, VERSION, "APPROVED"),
                "a1.register": lambda _: assets.register_asset(self.evidence, REFERENCE,
                                                              responsibility=Responsibility(self.request.owner)),
                "a6.activate": activate,
            }
            for index, action in enumerate(actions):
                active_action = action
                guard_write()
                steps[action](snapshot.asset_id)
                snapshot = self._snapshot(readers, member)
                if snapshot.actions != actions[index + 1:]:
                    raise SeedError("SEED_STATE_CHANGED")
            self.approval.require(APPLY, CHECK)
            assert_exclusive()
            return self._receipt(snapshot, "APPLIED", actions)


def main(argv=None, *, build: Callable[[str], MinimumAssetSeeder] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="read-only plan (default)")
    mode.add_argument("--apply", action="store_true", help="execute with an independently approved host")
    parser.add_argument("--approval-evidence-ref", required=True)
    parser.add_argument("--confirm-database")
    args = parser.parse_args(argv)
    try:
        if not APPROVAL_REF.fullmatch(args.approval_evidence_ref):
            raise SeedError("APPROVAL_EVIDENCE_REQUIRED")
        if args.apply and args.confirm_database != "abc_issue_fix_meta":
            raise SeedError("TARGET_CONFIRMATION_MISMATCH")
        if build is None:
            raise SeedError("APPROVAL_SOURCE_REQUIRED")
        seeder = build(args.approval_evidence_ref)
        result = seeder.apply() if args.apply else seeder.check()
        print(json.dumps(result, sort_keys=True))
        return 0
    except (SeedError, B1Error, AssetError) as error:
        code = error.code
    except AuthorizationDenied:
        code = "AUTHORIZATION_DENIED"
    except Exception:
        code = "SEED_UNAVAILABLE"
    print(json.dumps({"status": "REJECTED", "error_code": code}, sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
