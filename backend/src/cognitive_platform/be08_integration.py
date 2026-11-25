"""Coordinate one authorized, fixed, read-only A/B/C query."""

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
import json
import re
from typing import Literal, Protocol
from uuid import uuid4

from cognitive_platform.domains.a_assets.a123_model import AssetError, AssetKind, token
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a5_model import A5Error
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import (
    AssetVersion, CompatibilityProof, ConsumerDependency, LifecycleStatus,
)
from cognitive_platform.domains.a_assets.a6_service import LifecycleService
from cognitive_platform.domains.b_cognition.b1_model import B1Error
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError


def _digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _reference(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9._-]{1,128}", value) is not None


def _fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def _counts(value):
    return type(value) is tuple and bool(value) and all(type(count) is int and count >= 0 for count in value)


class IntegrationError(InternalCallError):
    def __init__(self, code, call_id=None):
        self.code = code
        self.call_id = call_id
        super().__init__(code)


@dataclass(frozen=True)
class FixedQuery:
    query_id: str
    digest: str
    expected: tuple[int, ...]

    def __post_init__(self):
        if not token(self.query_id) or not _digest(self.digest) or not _counts(self.expected):
            raise IntegrationError("INVALID_FIXED_QUERY")


@dataclass(frozen=True, order=True)
class ResourceRevision:
    resource_id: str
    revision: int
    source_id: str
    source_revision: int


@dataclass(frozen=True)
class MappingRevision:
    mapping_id: str
    revision: int
    b1_anchor: tuple[str, str, str, str]
    structure_digest: str
    resources: tuple[ResourceRevision, ...]
    approval_ref: str


@dataclass(frozen=True)
class RuntimeConfiguration:
    config_id: str
    revision: str
    digest: str
    validation_ref: str
    active: bool
    mapping: MappingRevision
    query_id: str
    query_digest: str


@dataclass(frozen=True)
class DependencySnapshot:
    asset: AssetVersion
    configuration: RuntimeConfiguration

    def references(self):
        return {
            "asset_id": self.asset.asset_id,
            "lifecycle_revision": self.asset.lifecycle_revision,
            "review_revision": self.asset.review_revision,
            "review_ref": self.asset.review_ref,
            "configuration": asdict(self.configuration),
        }

    def dependency(self):
        return ConsumerDependency("be08.query", self.configuration.query_id, _fingerprint(self.references()))


@dataclass(frozen=True)
class CompatibilityApproval:
    dependency: ConsumerDependency
    version: AssetVersion
    proof_ref: str


class CompatibilityRegistry(Protocol):
    def find(self, evidence: object, dependency: ConsumerDependency,
             version: AssetVersion) -> CompatibilityApproval | None: ...


class ExactCompatibility:
    """Expose the same trusted exact proof lookup to BE-08 and the A6 checker Port."""

    def __init__(self, registry: CompatibilityRegistry):
        self._registry = registry

    def proof_ref(self, evidence, dependency, version):
        if type(dependency) is not ConsumerDependency or not dependency.valid() or (
            dependency.resource != "be08.query" or not _digest(dependency.revision)
        ):
            return None
        proof = self._registry.find(evidence, dependency, version)
        if (type(proof) is CompatibilityApproval and proof.dependency == dependency
                and proof.version == version and _reference(proof.proof_ref)):
            return proof.proof_ref
        return None

    def check(self, evidence, dependency, version):
        if self.proof_ref(evidence, dependency, version) is not None:
            return CompatibilityProof(dependency, version, True)
        return None


class ResourceAvailability(Protocol):
    def is_available(self, evidence: object, resource: ResourceRevision) -> bool: ...


@dataclass(frozen=True)
class QueryAuthorization:
    request: AccessRequest
    dependency: ConsumerDependency
    proof_ref: str
    data_scope_ref: str = field(repr=False)


class QueryAuthorizer(Protocol):
    def authorize(self, evidence: object, request: AccessRequest,
                  dependency: ConsumerDependency, *, call_id: str,
                  configuration: RuntimeConfiguration) -> QueryAuthorization | None: ...


@dataclass(frozen=True)
class QueryExecution:
    dependency: ConsumerDependency
    configuration: RuntimeConfiguration
    authorization_ref: str
    counts: tuple[int, ...] = field(repr=False)


class ControlledQueries(Protocol):
    def describe(self, evidence: object, mapping_id: str, query_id: str) -> RuntimeConfiguration | None: ...

    def execute(self, evidence: object, snapshot: DependencySnapshot,
                authorization: QueryAuthorization, *, call_id: str) -> QueryExecution: ...


@dataclass(frozen=True)
class RuntimeEvidence:
    call_id: str
    started_at: datetime
    finished_at: datetime
    status: Literal["SUCCEEDED", "DENIED", "FAILED"]
    failure_code: str | None
    snapshot: DependencySnapshot | None
    compatibility_ref: str | None
    authorization_ref: str | None
    result_digest: str | None
    data_scope_ref: str | None = field(default=None, repr=False)


class EvidenceWriter(Protocol):
    def append(self, record: RuntimeEvidence) -> str: ...


@dataclass(frozen=True)
class QueryResult:
    evidence_id: str
    snapshot: DependencySnapshot
    counts: tuple[int, ...] = field(repr=False)


_DENIALS = frozenset({
    "AUTHORIZATION_DENIED", "ASSET_UNAVAILABLE", "DEPENDENCY_UNAVAILABLE", "DEPENDENCY_MISMATCH",
    "DEPENDENCY_CHANGED", "RESOURCE_UNAVAILABLE", "CONFIGURATION_UNAVAILABLE", "VERSION_INCOMPATIBLE",
    "REVIEWER_AUTH_UNVERIFIED", "PROFESSIONAL_EVIDENCE_CHANGED",
    "MAPPING_NOT_PUBLISHED", "MAPPING_REVOKED",
})
_PROFESSIONAL_FAILURES = {
    "NOT_FOUND": "DEPENDENCY_UNAVAILABLE",
    "ASSET_UNAVAILABLE": "ASSET_UNAVAILABLE",
    "VERSION_INCOMPATIBLE": "VERSION_INCOMPATIBLE",
    "REVIEWER_AUTH_UNVERIFIED": "REVIEWER_AUTH_UNVERIFIED",
    "B1_APPROVAL_REQUIRED": "PROFESSIONAL_EVIDENCE_CHANGED",
    "B1_VALIDATION_REQUIRED": "PROFESSIONAL_EVIDENCE_CHANGED",
    "PROFESSIONAL_EVIDENCE_CHANGED": "PROFESSIONAL_EVIDENCE_CHANGED",
    "WRITE_CONFLICT": "DEPENDENCY_CHANGED",
    "C1_VERSION_MISMATCH": "DEPENDENCY_CHANGED",
    "C1_STRUCTURE_MISMATCH": "DEPENDENCY_CHANGED",
    "STRUCTURE_UNAVAILABLE": "RESOURCE_UNAVAILABLE",
    "B1_VERSION_MISMATCH": "DEPENDENCY_MISMATCH",
    "FORMAL_REVISION_NOT_FOUND": "MAPPING_NOT_PUBLISHED",
    "FORMAL_REVISION_REVOKED": "MAPPING_REVOKED",
    "NOT_RELATIONAL": "DEPENDENCY_MISMATCH",
}


class IntegrationService:
    def __init__(self, assets: AssetService, lifecycle: LifecycleService, mappings: A5Service, *,
                 query: FixedQuery, writer: EvidenceWriter, compatibility: ExactCompatibility | None = None,
                 availability: ResourceAvailability | None = None, authorizer: QueryAuthorizer | None = None,
                 queries: ControlledQueries | None = None):
        self._assets, self._lifecycle, self._mappings = assets, lifecycle, mappings
        self._query, self._writer, self._compatibility = query, writer, compatibility
        self._availability, self._authorizer, self._queries = availability, authorizer, queries

    def _observe(self, evidence, asset_id, mapping_id):
        asset = self._assets.get_asset(evidence, asset_id)
        current = self._lifecycle.get_lifecycle(evidence, asset_id)
        if current is None or current.status is not LifecycleStatus.EFFECTIVE:
            raise IntegrationError("ASSET_UNAVAILABLE")
        version = current.version
        ref = version.key.ref
        if (asset.asset_id != asset_id or version.asset_id != asset_id or current.revision != version.lifecycle_revision
                or asset.snapshot.ref != ref or ref.kind is not AssetKind.B1_MODEL):
            raise IntegrationError("DEPENDENCY_MISMATCH")

        release = self._mappings.get_effective_revision(evidence, mapping_id)
        checked = self._mappings.derivation_input(evidence, mapping_id, revision=release.revision).snapshot
        anchor = (ref.domain, ref.object_id, version.key.version, version.digest)
        actual_anchor = checked.candidate.b1
        if (release.mapping_id != mapping_id or checked.mapping_id != mapping_id
                or checked.revision != release.revision or checked.candidate.kind != "RELATIONAL"
                or anchor != (actual_anchor.domain, actual_anchor.model, actual_anchor.version,
                actual_anchor.digest) or not _digest(checked.structure_digest) or not _reference(version.review_ref)):
            raise IntegrationError("DEPENDENCY_MISMATCH")

        resources = tuple(sorted(ResourceRevision(resource.resource_id, resource.revision, resource.source_id,
                                                  resource.source_revision)
                                 for resource in checked.candidate.resources))
        if self._availability is None or any(
            self._availability.is_available(evidence, resource) is not True for resource in resources
        ):
            raise IntegrationError("RESOURCE_UNAVAILABLE")
        mapping = MappingRevision(mapping_id, checked.revision, anchor, checked.structure_digest, resources,
                                  release.approval_ref)

        config = (self._queries.describe(evidence, mapping_id, self._query.query_id)
                  if self._queries is not None else None)
        if self._mappings.get_effective_revision(evidence, mapping_id) != release:
            raise IntegrationError("DEPENDENCY_CHANGED")
        if (type(config) is not RuntimeConfiguration or config.active is not True
                or type(config.mapping) is not MappingRevision or config.mapping != mapping
                or (config.query_id, config.query_digest) != (self._query.query_id, self._query.digest)
                or not token(config.config_id) or not token(config.revision) or not _digest(config.digest)
                or not _reference(config.validation_ref)):
            raise IntegrationError("CONFIGURATION_UNAVAILABLE")
        return DependencySnapshot(version, config)

    def describe_dependencies(self, evidence, asset_id, mapping_id):
        if type(asset_id) is not str or not re.fullmatch(r"[a-f0-9]{32}", asset_id) or not token(mapping_id):
            raise AuthorizationDenied()
        return self._observe(evidence, asset_id, mapping_id)

    def _guard(self, evidence, snapshot, call_id):
        dependency = snapshot.dependency()
        config = snapshot.configuration
        proof_ref = (self._compatibility.proof_ref(evidence, dependency, snapshot.asset)
                     if self._compatibility is not None else None)
        if proof_ref is None:
            raise IntegrationError("VERSION_INCOMPATIBLE")
        resolved = self._lifecycle.resolve_effective(evidence, snapshot.asset.asset_id, dependency=dependency)
        if resolved != snapshot.asset:
            raise IntegrationError("DEPENDENCY_CHANGED")
        scope = frozenset({
            f"a1/asset/{snapshot.asset.asset_id}", f"a5/mapping/{config.mapping.mapping_id}",
            f"c2/config/{config.config_id}", f"c2/query/{config.query_id}",
            *(f"c1/resource/{resource.resource_id}" for resource in config.mapping.resources),
        })
        request = AccessRequest("be08.query", "c2.runtime", scope)
        grant = (self._authorizer.authorize(evidence, request, dependency, call_id=call_id, configuration=config)
                 if self._authorizer is not None else None)
        if (type(grant) is not QueryAuthorization or grant.request != request or grant.dependency != dependency
                or not _reference(grant.proof_ref) or not _reference(grant.data_scope_ref)):
            raise AuthorizationDenied()
        if self._observe(evidence, snapshot.asset.asset_id, config.mapping.mapping_id) != snapshot:
            raise IntegrationError("DEPENDENCY_CHANGED")
        return proof_ref, grant

    def execute(self, evidence, asset_id, mapping_id):
        call_id, started_at = uuid4().hex, datetime.now(UTC)
        snapshot = proof_ref = grant = execution = result_digest = failure = None
        try:
            if type(asset_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", asset_id) or not token(mapping_id):
                raise AuthorizationDenied()
            snapshot = self.describe_dependencies(evidence, asset_id, mapping_id)
            proof_ref, grant = self._guard(evidence, snapshot, call_id)
            execution = self._queries.execute(evidence, snapshot, grant, call_id=call_id)
            if (type(execution) is not QueryExecution or execution.dependency != snapshot.dependency()
                    or execution.configuration != snapshot.configuration
                    or execution.authorization_ref != grant.proof_ref or not _counts(execution.counts)
                    or execution.counts != self._query.expected):
                raise IntegrationError("EXECUTION_MISMATCH")
            current_proof, current_grant = self._guard(evidence, snapshot, call_id)
            if current_proof != proof_ref or current_grant != grant:
                raise IntegrationError("DEPENDENCY_CHANGED")
            result_digest = _fingerprint(execution.counts)
        except AuthorizationDenied:
            failure = "AUTHORIZATION_DENIED"
        except (AssetError, A5Error, B1Error, C1Error) as error:
            failure = _PROFESSIONAL_FAILURES.get(error.code, "DEPENDENCY_UNAVAILABLE")
        except IntegrationError as error:
            failure = error.code if error.code in _DENIALS | {"EXECUTION_MISMATCH"} else "QUERY_UNAVAILABLE"
        except Exception:
            failure = "QUERY_UNAVAILABLE"

        status = "SUCCEEDED" if failure is None else "DENIED" if failure in _DENIALS else "FAILED"
        record = RuntimeEvidence(call_id, started_at, datetime.now(UTC), status, failure, snapshot,
                                 proof_ref, grant.proof_ref if grant else None, result_digest,
                                 grant.data_scope_ref if failure is None else None)
        try:
            saved = self._writer.append(record)
        except Exception:
            saved = None
        if type(saved) is not str or saved != call_id:
            raise IntegrationError("EVIDENCE_UNAVAILABLE", call_id)
        if failure is not None:
            raise IntegrationError(failure, call_id)
        return QueryResult(call_id, snapshot, execution.counts)
