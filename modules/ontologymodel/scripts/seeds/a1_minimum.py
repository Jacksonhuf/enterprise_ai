"""Seed one reviewed B1 model into A1 and activate it through A6.

This tool composes public domain services. It does not write module tables,
create schema, or bypass professional approval and lifecycle checks.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from typing import Mapping

from cognitive_platform.domains.a_assets.a123_model import (
    AssetError, AssetKind, ProfessionalRef, Responsibility, SubjectRef,
)
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization,
)
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Limits, Member, Model, Version, package
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TTL = ROOT / "backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl"
DEFAULT_TTL_SHA256 = "e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3"
DEFAULT_DOMAIN = "abc-val"
DEFAULT_MODEL = "supply-chain"
DEFAULT_VERSION = "1.1.0"
DEFAULT_LABEL = "ABC-VAL supply chain"
DEFAULT_OWNER = "abc-val-steward"
DEFAULT_OPERATOR = "abc-val-steward"
DEFAULT_APPLICATION = "a1-minimum-seed"
APPROVAL_REF = re.compile(r"[A-Za-z0-9._-]{1,128}")


class SeedError(Exception):
    """A seed gate rejected the operation using a stable, non-secret code."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class MinimumAssetSpec:
    domain: str = DEFAULT_DOMAIN
    model: str = DEFAULT_MODEL
    version: str = DEFAULT_VERSION
    label: str = DEFAULT_LABEL
    owner_kind: str = "USER"
    owner_subject: str = DEFAULT_OWNER
    ttl_path: Path = DEFAULT_TTL
    ttl_sha256: str = DEFAULT_TTL_SHA256
    approval_evidence_ref: str = ""

    @property
    def model_key(self) -> Model:
        return Model(self.domain, self.model)

    @property
    def package_key(self) -> Version:
        return Version(self.model_key, self.version)

    @property
    def professional_ref(self) -> ProfessionalRef:
        return ProfessionalRef(AssetKind.B1_MODEL, self.model, self.domain)

    @property
    def professional_version(self) -> ProfessionalVersion:
        return ProfessionalVersion(self.professional_ref, self.version)

    @property
    def owner(self) -> SubjectRef:
        return SubjectRef(self.owner_kind, self.owner_subject)

    def validate(self):
        if not self.model_key.valid() or not self.package_key.valid():
            raise SeedError("INVALID_ASSET_SPEC")
        try:
            self.professional_ref.validate()
            self.owner.scope()
        except AuthorizationDenied:
            raise SeedError("INVALID_ASSET_SPEC") from None
        except AssetError:
            raise SeedError("INVALID_ASSET_SPEC") from None
        if (not isinstance(self.label, str) or not self.label.strip() or self.label != self.label.strip()
                or len(self.label) > 160
                or not isinstance(self.ttl_path, Path)
                or not isinstance(self.ttl_sha256, str)
                or re.fullmatch(r"[a-f0-9]{64}", self.ttl_sha256) is None):
            raise SeedError("INVALID_ASSET_SPEC")
        if APPROVAL_REF.fullmatch(self.approval_evidence_ref) is None:
            raise SeedError("APPROVAL_EVIDENCE_REQUIRED")

    def read_member(self) -> tuple[str, bytes]:
        self.validate()
        try:
            content = self.ttl_path.read_bytes()
        except OSError:
            raise SeedError("TTL_INPUT_UNAVAILABLE") from None
        # Git may materialize the pinned LF blob with CRLF on Windows. Validate
        # and import the repository content, not a host-specific checkout form.
        content = content.replace(b"\r\n", b"\n")
        if sha256(content).hexdigest() != self.ttl_sha256:
            raise SeedError("TTL_DIGEST_MISMATCH")
        return self.ttl_path.name, content


SEED_ACTIONS = {
    "b1.register": frozenset({"b1.model"}),
    "b1.read": frozenset({"b1.model", "b1.version"}),
    "b1.import": frozenset({"b1.version"}),
    "b1.review": frozenset({"b1.version"}),
    "a1.register": frozenset({"a1.binding"}),
    "a1.read": frozenset({"a1.binding"}),
    "a3.assign": frozenset({"a1.binding"}),
    "a123.read": frozenset({"a123.asset"}),
    "a6.activate": frozenset({"a6.lifecycle"}),
    "a6.read": frozenset({"a6.lifecycle"}),
}


class SeedAuthority:
    """An explicit local G1 boundary for a delegated, single-run seed.

    Both principals must receive grants for every request. The accepted actions,
    resources, scopes, professional selection, owner, and approval evidence are
    fixed at construction; command input cannot expand them.
    """

    def __init__(self, spec: MinimumAssetSpec, *, operator: str, application: str):
        spec.validate()
        try:
            self.user = Principal(PrincipalKind.USER, operator)
            self.application = Principal(PrincipalKind.APPLICATION, application)
            self.context = SecurityContext(
                CallMode.DELEGATED, self.user, self.application, source="a1-minimum-seed",
            )
            self.owner = spec.owner
            owner_scope = self.owner.scope()
        except Exception:
            raise SeedError("INVALID_SEED_IDENTITY") from None
        self.evidence = object()
        self._model = spec.model_key
        self._version = spec.package_key
        self._approval_evidence_ref = spec.approval_evidence_ref
        self._package_digest = None
        self._scopes = {
            self._model.scope(),
            self._version.scope(),
            spec.professional_ref.scope(),
            owner_scope,
        }
        self._permissions = {action: set(resources) for action, resources in SEED_ACTIONS.items()}

    def permit(self, action: str, resource: str, *scopes: str):
        """Add an exact read boundary for an observer such as A4 tests."""
        if not action or not resource or not all(isinstance(scope, str) and scope for scope in scopes):
            raise SeedError("INVALID_PERMISSION")
        self._permissions.setdefault(action, set()).add(resource)
        self._scopes.update(scopes)

    def permit_asset(self, asset_id: str):
        if not isinstance(asset_id, str) or re.fullmatch(r"[a-f0-9]{32}", asset_id) is None:
            raise SeedError("INVALID_ASSET_ID")
        self._scopes.add(f"a1/asset/{asset_id}")

    def bind_package_digest(self, digest: str):
        if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
            raise SeedError("INVALID_PACKAGE_DIGEST")
        if self._package_digest is not None and self._package_digest != digest:
            raise SeedError("PACKAGE_DIGEST_CHANGED")
        self._package_digest = digest

    def authenticate(self, evidence):
        return self.context if evidence is self.evidence else None

    def grant(self, principal, request):
        permitted_resources = self._permissions.get(request.action)
        if (principal not in (self.user, self.application)
                or request.resource not in (permitted_resources or ())
                or not request.scope <= self._scopes):
            return None
        return Grant(principal, request.action, request.resource, request.scope)

    def eligible(self, evidence, subject):
        return evidence is self.evidence and subject == self.owner

    def verify(self, claim: ReviewClaim):
        expected_version = ProfessionalVersion(
            ProfessionalRef(AssetKind.B1_MODEL, self._model.model, self._model.domain),
            self._version.version,
        )
        if (claim.key == expected_version and claim.digest == self._package_digest
                and type(claim.revision) is int and claim.revision > 0
                and isinstance(claim.reviewed_at, datetime)):
            return ReviewerAuthorization(claim, ReviewDecision.ALLOW, self._approval_evidence_ref)
        return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)


def _validation_passed(levels) -> bool:
    if type(levels) not in (list, tuple) or len(levels) != 4:
        return False
    return all(
        isinstance(level, dict) and level.get("stage") == stage and (
            level.get("applicable") is True and level.get("status") == "PASSED"
            or stage == 4 and level.get("applicable") is False and level.get("status") == "NOT_APPLICABLE"
        )
        for stage, level in enumerate(levels, 1)
    )


class MinimumAssetSeeder:
    def __init__(self, b1, assets, lifecycle, authority: SeedAuthority, spec: MinimumAssetSpec):
        self._b1 = b1
        self._assets = assets
        self._lifecycle = lifecycle
        self._authority = authority
        self.spec = spec

    def _package(self):
        try:
            row = self._b1.read_package(self._authority.evidence, self.spec.package_key)
        except B1Error as error:
            if error.code == "NOT_FOUND":
                return None
            raise
        if type(row) is not dict or row.get("key") != self.spec.package_key:
            raise SeedError("B1_PACKAGE_CONFLICT")
        digest = row.get("digest")
        members = row.get("members")
        if not isinstance(digest, str) or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
            raise SeedError("B1_PACKAGE_CONFLICT")
        if type(members) not in (list, tuple):
            raise SeedError("B1_PACKAGE_CONFLICT")
        member_name, content = self.spec.read_member()
        expected = ((member_name, content, self.spec.ttl_sha256),)
        if tuple(members) != expected:
            raise SeedError("B1_PACKAGE_CONFLICT")
        try:
            _, calculated, _ = package([Member(member_name, content)], Limits())
        except B1Error:
            raise SeedError("B1_PACKAGE_CONFLICT") from None
        if calculated != digest or not _validation_passed(row.get("validation")):
            raise SeedError("B1_PACKAGE_CONFLICT")

        reviews = row.get("reviews")
        if type(reviews) not in (list, tuple):
            raise SeedError("B1_REVIEW_CONFLICT")
        if not reviews:
            review_revision = 0
        elif len(reviews) == 1:
            review = reviews[0]
            if (not isinstance(review, dict) or review.get("outcome") != "APPROVED"
                    or type(review.get("revision")) is not int or review["revision"] != 1
                    or not isinstance(review.get("created_at"), datetime)):
                raise SeedError("B1_REVIEW_CONFLICT")
            review_revision = 1
        else:
            raise SeedError("B1_REVIEW_CONFLICT")
        return {"row": row, "digest": digest, "review_revision": review_revision}

    def _asset(self):
        asset_id = self._assets.find_by_professional_ref(
            self._authority.evidence, self.spec.professional_ref,
        )
        if asset_id is None:
            return None, None
        self._authority.permit_asset(asset_id)
        asset = self._assets.get_asset(self._authority.evidence, asset_id)
        if asset is None or asset.asset_id != asset_id:
            raise SeedError("A1_ASSET_CONFLICT")
        return asset_id, asset

    def _check(self):
        # Verify the immutable input before the first possible write, including
        # when the database has no B1 model yet.
        self.spec.read_member()
        models = self._b1.catalog(self._authority.evidence, (self.spec.model_key,))
        if len(models) > 1 or models and models[0] != {"key": self.spec.model_key, "label": self.spec.label}:
            raise SeedError("B1_MODEL_CONFLICT")
        model_exists = bool(models)
        package_state = self._package() if model_exists else None
        asset_id, asset = self._asset()
        lifecycle = (
            self._lifecycle.get_lifecycle(self._authority.evidence, asset_id)
            if asset_id is not None else None
        )

        if asset is not None:
            snapshot = asset.snapshot
            if (snapshot.ref != self.spec.professional_ref
                    or snapshot.technical_type != "SEMANTIC_MODEL"
                    or snapshot.source_revision is not None
                    or asset.metadata.name != self.spec.label
                    or asset.responsibility.owner != self.spec.owner):
                raise SeedError("A1_ASSET_CONFLICT")

        review_revision = package_state["review_revision"] if package_state is not None else None
        if lifecycle is not None:
            version = lifecycle.version
            if (lifecycle.status is not LifecycleStatus.EFFECTIVE
                    or package_state is None
                    or review_revision == 0
                    or version.key != self.spec.professional_version
                    or version.digest != package_state["digest"]
                    or version.review_revision != review_revision
                    or version.review_ref != self.spec.approval_evidence_ref):
                raise SeedError("A6_LIFECYCLE_CONFLICT")

        actions = []
        if not model_exists:
            actions.append("b1.register")
        if package_state is None:
            actions.extend(("b1.import", "b1.review"))
        elif review_revision == 0:
            actions.append("b1.review")
        if asset_id is None:
            actions.append("a1.register")
        if lifecycle is None:
            actions.append("a6.activate")

        return {
            "models": models,
            "package": package_state,
            "asset_id": asset_id,
            "asset": asset,
            "lifecycle": lifecycle,
            "actions": actions,
        }

    @staticmethod
    def _ready(status, actions):
        return {
            "status": status,
            "next_actions": actions,
        }

    def check(self):
        state = self._check()
        status = "ALREADY_READY" if not state["actions"] else "READY"
        return {
            **self._ready(status, state["actions"]),
            "mode": "CHECK",
            "model": self.spec.model_key.scope(),
            "version": self.spec.version,
            "asset_id": state["asset_id"],
            "ttl_sha256": self.spec.ttl_sha256,
            "approval_evidence_ref": self.spec.approval_evidence_ref,
            "checks": {
                "b1_model": "PRESENT" if state["models"] else "MISSING",
                "b1_package": "PRESENT" if state["package"] is not None else "MISSING",
                "b1_review": "APPROVED" if state["package"] is not None
                and state["package"]["review_revision"] == 1 else "MISSING",
                "a1_asset": "PRESENT" if state["asset_id"] is not None else "MISSING",
                "a6_lifecycle": "EFFECTIVE" if state["lifecycle"] is not None else "MISSING",
            },
        }

    def apply(self):
        initial = self.check()
        actions = list(initial["next_actions"])
        if not actions:
            return {**initial, "mode": "APPLY", "applied": []}

        try:
            if "b1.register" in actions:
                self._b1.register(self._authority.evidence, self.spec.model_key, self.spec.label)
            if "b1.import" in actions:
                member_name, content = self.spec.read_member()
                self._b1.import_package(
                    self._authority.evidence,
                    self.spec.package_key,
                    (Member(member_name, content),),
                )
            if "b1.review" in actions:
                self._b1.record_review(self._authority.evidence, self.spec.package_key, "APPROVED")
            if "a1.register" in actions:
                self._assets.register_asset(
                    self._authority.evidence,
                    self.spec.professional_ref,
                    responsibility=Responsibility(self.spec.owner),
                )
            final_state = self._check()
            if "a6.activate" in actions:
                if final_state["asset_id"] is None:
                    raise SeedError("A1_ASSET_MISSING")
                if final_state["package"] is None or final_state["package"]["review_revision"] == 0:
                    raise SeedError("B1_REVIEW_MISSING")
                self._authority.bind_package_digest(final_state["package"]["digest"])
                request_id = sha256(
                    f"{self.spec.package_key.scope()}\0{self.spec.ttl_sha256}\0"
                    f"{self.spec.approval_evidence_ref}".encode("utf-8")
                ).hexdigest()[:32]
                self._lifecycle.activate(
                    self._authority.evidence,
                    final_state["asset_id"],
                    self.spec.professional_version,
                    expected_revision=0,
                    reason="A1 minimum seed from approved B1 package",
                    request_id=request_id,
                )
        except SeedError:
            raise
        except (B1Error, AssetError) as error:
            raise SeedError(error.code) from None
        except AuthorizationDenied:
            raise SeedError("AUTHORIZATION_DENIED") from None
        except Exception:
            raise SeedError("SEED_UNAVAILABLE") from None

        final = self.check()
        if final["status"] != "ALREADY_READY":
            raise SeedError("POSTCONDITION_FAILED")
        return {
            **final,
            "mode": "APPLY",
            "applied": actions,
        }


def validate_invocation(
    *, applying: bool, database: str | None, confirmation: str | None, approval_evidence_ref: str | None,
):
    if not database:
        raise SeedError("DATABASE_CONFIG_MISSING")
    if applying and not confirmation:
        raise SeedError("TARGET_CONFIRMATION_REQUIRED")
    if applying and confirmation != database:
        raise SeedError("TARGET_CONFIRMATION_MISMATCH")
    if not approval_evidence_ref or APPROVAL_REF.fullmatch(approval_evidence_ref) is None:
        raise SeedError("APPROVAL_EVIDENCE_REQUIRED")


def _mysql_config(environ: Mapping[str, str]):
    database = environ.get("MYSQL_DATABASE")
    try:
        port = int(environ.get("MYSQL_PORT", "3306"))
    except ValueError:
        raise SeedError("DATABASE_CONFIG_INVALID") from None
    if not database or not environ.get("MYSQL_USER") or not 1 <= port <= 65535:
        raise SeedError("DATABASE_CONFIG_MISSING")
    return {
        "host": environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": port,
        "database": database,
        "user": environ["MYSQL_USER"],
        "password": environ.get("MYSQL_PASSWORD"),
    }


def _mysql_services(config, authority):
    import mysql.connector

    from cognitive_platform.domains.a_assets import a123_mysql, a6_mysql
    from cognitive_platform.domains.b_cognition import b1_mysql

    def connect():
        return mysql.connector.connect(**config)

    providers = {"identity_provider": authority, "policy_provider": authority}
    b1 = B1Service(b1_mysql.MySQLRepository(connect), **providers)
    assets = AssetService(
        a123_mysql.MySQLRepository(connect),
        ProfessionalSources(b1=b1, c1=None, a5=None),
        directory=authority,
        **providers,
    )
    approval = B1LifecycleAdapter(b1, reviewer_verifier=authority)
    lifecycle = LifecycleService(
        a6_mysql.MySQLRepository(connect), assets, approval, **providers,
    )
    return b1, assets, lifecycle, approval


def _parser():
    parser = argparse.ArgumentParser(
        description="Check or apply the minimum reviewed B1 -> A1 -> A6 asset seed.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="read-only readiness check (default)")
    mode.add_argument("--apply", action="store_true", help="apply the explicitly approved seed")
    parser.add_argument("--confirm-database", help="must equal MYSQL_DATABASE when applying")
    parser.add_argument("--approval-evidence-ref",
                        help="external approval record reference; not a credential")
    parser.add_argument("--ttl", type=Path, default=DEFAULT_TTL)
    parser.add_argument("--ttl-sha256", default=DEFAULT_TTL_SHA256)
    parser.add_argument("--domain", default=DEFAULT_DOMAIN)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--label", default=DEFAULT_LABEL)
    parser.add_argument("--owner-kind", choices=("USER", "GROUP"), default="USER")
    parser.add_argument("--owner", default=DEFAULT_OWNER)
    parser.add_argument("--operator", default=DEFAULT_OPERATOR)
    parser.add_argument("--application", default=DEFAULT_APPLICATION)
    return parser


def _public_payload(status, *, database=None, **values):
    return {
        "status": status,
        "database": database,
        **values,
    }


def main(argv=None, *, environ=None, service_factory=None):
    args = _parser().parse_args(argv)
    environment = os.environ if environ is None else environ
    database = environment.get("MYSQL_DATABASE")
    applying = args.apply
    try:
        validate_invocation(
            applying=applying,
            database=database,
            confirmation=args.confirm_database,
            approval_evidence_ref=args.approval_evidence_ref,
        )
        spec = MinimumAssetSpec(
            domain=args.domain,
            model=args.model,
            version=args.version,
            label=args.label,
            owner_kind=args.owner_kind,
            owner_subject=args.owner,
            ttl_path=args.ttl,
            ttl_sha256=args.ttl_sha256,
            approval_evidence_ref=args.approval_evidence_ref,
        )
        spec.read_member()
        authority = SeedAuthority(spec, operator=args.operator, application=args.application)
        if service_factory is None:
            b1, assets, lifecycle, _ = _mysql_services(_mysql_config(environment), authority)
        else:
            b1, assets, lifecycle, _ = service_factory(authority, spec)
        seeder = MinimumAssetSeeder(b1, assets, lifecycle, authority, spec)
        result = seeder.apply() if applying else seeder.check()
        print(json.dumps(_public_payload(result.pop("status"), database=database, **result), sort_keys=True))
        return 0
    except SeedError as error:
        print(json.dumps(_public_payload(
            "REJECTED", database=database, error_code=error.code, mode="APPLY" if applying else "CHECK",
        ), sort_keys=True))
        return 2
    except Exception:
        print(json.dumps(_public_payload(
            "FAILED", database=database, error_code="SEED_UNAVAILABLE",
            mode="APPLY" if applying else "CHECK",
        ), sort_keys=True))
        return 1


if __name__ == "__main__":
    sys.exit(main())
