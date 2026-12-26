"""Observe exact public A5, B1, C1 and A6 dependencies for C2."""

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Protocol

from pydantic import TypeAdapter

from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind
from cognitive_platform.domains.a_assets.a5_model import A5Error, DerivationInput, Resource
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus
from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model, Version
from cognitive_platform.shared.errors import AuthorizationDenied

from .c1_model import C1Error
from .c2_model import C2Error, Dependencies, Ref, ResourceRef, RuntimeKey, digest


class UpstreamReadiness(Protocol):
    """C2 expects resource availability decisions from C1."""

    def resource(self, evidence: object, resource: Resource) -> str | None: ...


class C1Readiness:
    """Adapt live C1 relation checks without caching or treating outages as revocations."""

    def __init__(self, c1):
        self._c1 = c1

    def resource(self, evidence, resource: Resource):
        return self._c1.relation_readiness(
            evidence, source_id=resource.source_id, source_revision=resource.source_revision,
            resource_id=resource.resource_id, revision=resource.revision,
        ).availability_ref


@dataclass(frozen=True)
class ConnectionRef:
    source_id: str
    revision: int
    host: str = field(repr=False)
    port: int
    credential_ref: str = field(repr=False)


@dataclass(frozen=True)
class Observation:
    dependencies: Dependencies
    derivation: DerivationInput = field(repr=False)
    connection: ConnectionRef = field(repr=False)


class DependencyReader(Protocol):
    def observe(self, evidence: object, key: RuntimeKey) -> Observation: ...


class PublicDependencies:
    def __init__(self, *, a5, b1, c1, a6, approvals, readiness: UpstreamReadiness):
        self._a5 = a5
        self._b1 = b1
        self._c1 = c1
        self._a6 = a6
        self._approvals = approvals
        self._readiness = readiness

    def observe(self, evidence, key):
        try:
            return self._observe(evidence, key)
        except AuthorizationDenied:
            raise
        except (A5Error, AssetError, B1Error, C1Error) as exc:
            if exc.code in {"C1_VERSION_MISMATCH", "C1_STRUCTURE_MISMATCH", "B1_VERSION_MISMATCH",
                            "PROFESSIONAL_EVIDENCE_CHANGED"}:
                raise C2Error("DEPENDENCY_CHANGED") from None
            if exc.code == "B1_APPROVAL_REQUIRED":
                raise C2Error("ASSET_INACTIVE") from None
            if isinstance(exc, A5Error):
                if exc.code == "FORMAL_REVISION_REVOKED":
                    raise C2Error("MAPPING_UNAVAILABLE") from None
                if exc.code == "FORMAL_REVISION_NOT_FOUND":
                    raise C2Error("MAPPING_NOT_PUBLISHED") from None
                if exc.code == "NOT_RELATIONAL":
                    raise C2Error("DEPENDENCY_MISMATCH") from None
            # Upstream NOT_FOUND may be a visibility decision. Only authoritative
            # lifecycle/readiness results can persist a shared revocation.
            raise C2Error("DEPENDENCY_UNAVAILABLE") from None

    def _observe(self, evidence, key):
        current = self._a6.get_lifecycle(evidence, key.asset_id)
        if current is None or current.status != LifecycleStatus.EFFECTIVE:
            raise C2Error("ASSET_INACTIVE")
        version = current.version
        ref = version.key.ref
        if (version.asset_id != key.asset_id or version.lifecycle_revision != current.revision
                or ref.kind is not AssetKind.B1_MODEL):
            raise C2Error("DEPENDENCY_MISMATCH")
        release = self._a5.get_effective_revision(evidence, key.mapping_id)
        derivation = self._a5.derivation_input(evidence, key.mapping_id, revision=release.revision)
        snapshot = derivation.snapshot
        if (release.mapping_id != key.mapping_id or snapshot.mapping_id != key.mapping_id
                or snapshot.revision != release.revision or snapshot.candidate.kind != "RELATIONAL"):
            raise C2Error("DEPENDENCY_MISMATCH")
        anchor = snapshot.candidate.b1
        if (ref.domain, ref.object_id, version.key.version, version.digest) != (
                anchor.domain, anchor.model, anchor.version, anchor.digest):
            raise C2Error("DEPENDENCY_CHANGED")
        b1_key = Version(Model(anchor.domain, anchor.model), anchor.version)
        package = self._b1.read_package(evidence, b1_key)
        if (package["key"] != b1_key or package["digest"] != anchor.digest
                or tuple(package["members"]) != derivation.members
                or tuple((name, checksum) for name, _, checksum in derivation.members) != snapshot.members
                or not derivation.members
                or any(sha256(content).hexdigest() != checksum for _, content, checksum in derivation.members)):
            raise C2Error("DEPENDENCY_CHANGED")
        approval = self._approvals.read_approval(evidence, version.key)
        if approval != (version.digest, version.review_revision, version.review_ref):
            raise C2Error("DEPENDENCY_CHANGED")

        refs = sorted(snapshot.candidate.resources, key=lambda resource: resource.resource_id)
        if len({(item.source_id, item.source_revision) for item in refs}) != 1:
            raise C2Error("UNSUPPORTED_MAPPING")
        if len({row.database for row in derivation.relations}) != 1:
            raise C2Error("UNSUPPORTED_MAPPING")
        source_id, source_revision = refs[0].source_id, refs[0].source_revision
        source = self._c1.get_source(evidence, source_id)
        if not source.get("enabled", True):
            raise C2Error("RESOURCE_INACTIVE")
        if (source["source_id"], source["revision"], source["kind"]) != (source_id, source_revision, "MYSQL"):
            raise C2Error("DEPENDENCY_CHANGED")
        resources = []
        for ref in refs:
            row = self._c1.get_resource(evidence, ref.resource_id, source_ids=(source_id,))
            if (row["resource_id"], row["source_id"], row["revision"], row["kind"]) != (
                    ref.resource_id, source_id, ref.revision, "RELATIONAL"):
                raise C2Error("DEPENDENCY_CHANGED")
            available = self._readiness.resource(evidence, ref)
            if available is None:
                raise C2Error("RESOURCE_INACTIVE")
            resources.append(ResourceRef(resource_id=ref.resource_id, revision=ref.revision,
                                         availability_ref=available))
        credential_ref = source.get("credential_ref")
        if not credential_ref:
            raise C2Error("CREDENTIAL_UNAVAILABLE")
        connection = ConnectionRef(source_id, source_revision, source["host"], source["port"],
                                   TypeAdapter(Ref).validate_python(credential_ref, strict=True))
        if (self._a5.get_effective_revision(evidence, key.mapping_id) != release
                or self._a6.get_lifecycle(evidence, key.asset_id) != current):
            raise C2Error("DEPENDENCY_CHANGED")
        dependencies = Dependencies(
            key=key, lifecycle_revision=current.revision, review_revision=version.review_revision,
            review_ref=version.review_ref, model_domain=anchor.domain, model_id=anchor.model,
            model_version=anchor.version, model_digest=anchor.digest, mapping_revision=release.revision,
            mapping_digest=digest(snapshot.candidate.model_dump(mode="json")), mapping_approval_ref=release.approval_ref,
            structure_digest=snapshot.structure_digest, source_id=source_id, source_revision=source_revision,
            resources=tuple(resources), connection_digest=digest((source["host"], source["port"], credential_ref)),
        )
        return Observation(dependencies, derivation, connection)
