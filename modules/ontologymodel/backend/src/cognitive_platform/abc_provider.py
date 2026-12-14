"""Compose A/B/C consumers from dependencies owned by the trusted host."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from mysql.connector.abstracts import MySQLConnectionAbstract

from cognitive_platform.domains.a_assets import a5_mysql
from cognitive_platform.domains.a_assets.a123_mysql import MySQLRepository as AssetRepository
from cognitive_platform.domains.a_assets.a123_service import AssetService, ResponsibilityDirectory
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import (
    A4Reader, ContextLevel, ContextQuery, DiscoverQuery, DiscoveryScope, ExactReference, ExecutionReferences, View,
)
from cognitive_platform.domains.a_assets.a4_mysql import MySQLProjection
from cognitive_platform.domains.a_assets.a4_search import SearchSources
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_associations import AssociationService
from cognitive_platform.domains.a_assets.a5_mysql import MySQLRepository as MappingRepository
from cognitive_platform.domains.a_assets.a5_service import A5Service, StructureReader
from cognitive_platform.domains.a_assets.a6_model import AssetVersion, ConsumerDependency
from cognitive_platform.domains.a_assets.a6_mysql import MySQLRepository as LifecycleRepository
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter, CompatibilityChecker, LifecycleService, ReviewerAuthorizationVerifier,
)
from cognitive_platform.domains.a_assets.be11_professional import B2Approval, EffectiveVersions, ProfessionalApprovals
from cognitive_platform.domains.a_assets.be13_professional import (
    AnalysisApprovals, B3Approval, CompatibilityProof, FormalReferences, MethodApproval, ReferenceReader,
    ResourceEffectivity,
)
from cognitive_platform.domains.b_cognition.b1_model import Version
from cognitive_platform.domains.b_cognition.b1_mysql import MySQLRepository as B1Repository
from cognitive_platform.domains.b_cognition.b1_search import B1Search
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.b_cognition.b2_model import (
    B2Reference, MetricSlice, MetricSourceSelection, ReviewedMetricSource,
)
from cognitive_platform.domains.b_cognition.b2_mysql import MySQLRepository as B2Repository
from cognitive_platform.domains.b_cognition.b2_service import B2Service
from cognitive_platform.domains.b_cognition.b32_model import B3Reference
from cognitive_platform.domains.b_cognition.b3_mysql import MySQLRepository as B3Repository
from cognitive_platform.domains.b_cognition.b3_service import B3Service
from cognitive_platform.domains.c_resources.c1_mysql import MySQLRepository as C1Repository
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_dependencies import PublicDependencies, UpstreamReadiness
from cognitive_platform.domains.c_resources.c2_fact_evidence import FactRequest, VerifiedFacts
from cognitive_platform.domains.c_resources.c2_fact_ports import FactPortProviders
from cognitive_platform.domains.c_resources.c2_model import (
    AuditPort, ConfigRef, ConfirmationAuthority, Limits, QueryProvider, QueryRequest, QueryResult, RuntimeKey,
    RuntimeStatus, ScopeAuthority,
)
from cognitive_platform.domains.c_resources.c2_mysql import MySQLRuntimeRepository
from cognitive_platform.domains.c_resources.c2_ontop import DeploymentResolver, OntopAdapter
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest, IdentityProvider, PolicyProvider


Connect = Callable[[], MySQLConnectionAbstract]


@dataclass(frozen=True, repr=False)
class AbcConnections:
    a123: Connect
    a4: Connect
    a5: Connect
    a6: Connect
    b1: Connect
    c1: Connect
    c2: Connect
    a5_associations: Connect | None = None


class B2Reviews(Protocol):
    def read_approval(self, evidence: object, reference: B2Reference) -> B2Approval | None: ...


class B32Reviews(Protocol):
    def read(self, evidence: object, object_id: str, revision: int, digest: str) -> MethodApproval | None: ...


class B3Reviews(Protocol):
    def read(self, evidence: object, reference: B3Reference) -> B3Approval | None: ...


class ResourceEffectivityReader(Protocol):
    def read(self, evidence: object, resource_id: str) -> ResourceEffectivity | None: ...


class ReferenceCompatibilityReader(Protocol):
    def read(self, evidence: object, declared: object, effective: object) -> CompatibilityProof | None: ...


class AnnotationVerifier(Protocol):
    def effective_revision(self, evidence: object, key: Version, digest: str, iri: str) -> int | None: ...


@dataclass(frozen=True, repr=False)
class B2Dependencies:
    connect: Connect
    reviews: B2Reviews
    metric_source_reader: Callable[
        [object, B2Reference, MetricSourceSelection, MetricSlice], ReviewedMetricSource | None,
    ] | None = None


@dataclass(frozen=True, repr=False)
class B3Dependencies:
    connect: Connect
    method_reviews: B32Reviews
    reviews: B3Reviews
    resource_effectivity: ResourceEffectivityReader | None = None
    reference_compatibility: ReferenceCompatibilityReader | None = None


class RuntimeStatusReader(Protocol):
    def __call__(self, evidence: object, key: RuntimeKey, *, ref: ConfigRef | None = None) -> RuntimeStatus: ...


class EffectiveVersionReader(Protocol):
    def __call__(
        self, evidence: object, asset_id: str, *, dependency: ConsumerDependency,
    ) -> AssetVersion: ...


@dataclass(frozen=True, repr=False)
class AbcProviders:
    a4: A4Reader
    c2_query: QueryProvider
    c2_status: RuntimeStatusReader
    authorize: Callable[[object, AccessRequest], AccessRequest]
    resolve_effective: EffectiveVersionReader
    assets: AssetService
    models: B1Service
    rebuild_projection: Callable[[tuple[str, ...]], dict[str, str]] | None = None
    c2_facts: Callable[[object, FactRequest], VerifiedFacts] | None = None


@dataclass(frozen=True, repr=False)
class _A4Consumer:
    _service: A4Service

    def discover(self, evidence: object, query: DiscoverQuery = DiscoverQuery()) -> dict:
        return self._service.discover(evidence, query)

    def get_context(
        self, evidence: object, asset_id: str, *, level: ContextLevel = ContextLevel.SUMMARY,
        view: View = View.CONSUMER, exact: ExactReference | None = None,
    ) -> dict:
        return self._service.get_context(evidence, asset_id, level=level, view=view, exact=exact)

    def get_context_bundle(self, evidence: object, query: ContextQuery) -> dict:
        return self._service.get_context_bundle(evidence, query)


@dataclass(frozen=True, repr=False)
class _C2Query:
    _service: C2Service

    def execute_semantic_query(self, evidence: object, request: QueryRequest) -> QueryResult:
        return self._service.execute_semantic_query(evidence, request)


def _require_method(name, provider, method):
    if not callable(getattr(provider, method, None)):
        raise TypeError(f"{name} must provide {method}()")


def build_abc_providers(
    *,
    connections: AbcConnections,
    identity_provider: IdentityProvider,
    policy_provider: PolicyProvider,
    discovery_scope: DiscoveryScope,
    reviewer_verifier: ReviewerAuthorizationVerifier,
    structure_reader: StructureReader,
    resource_readiness: UpstreamReadiness,
    deployment_resolver: DeploymentResolver,
    confirmation_authority: ConfirmationAuthority,
    scope_authority: ScopeAuthority,
    audit_port: AuditPort,
    c2_limits: Limits,
    version_compatibility: CompatibilityChecker | None = None,
    annotation_verifier: AnnotationVerifier | None = None,
    cursor_key: bytes | None = None,
    projection_evidence: Callable[[str], object] | None = None,
    b2: B2Dependencies | None = None,
    b3: B3Dependencies | None = None,
    responsibility_directory: ResponsibilityDirectory | None = None,
    execution_references: ExecutionReferences | None = None,
    fact_providers: FactPortProviders | None = None,
) -> AbcProviders:
    """Build read/query services without opening any of the supplied connections."""
    if not isinstance(connections, AbcConnections):
        raise TypeError("connections must be AbcConnections")
    for name in ("a123", "a4", "a5", "a6", "b1", "c1", "c2"):
        if not callable(getattr(connections, name)):
            raise TypeError(f"connections.{name} must be callable")
    if connections.a5_associations is not None and not callable(connections.a5_associations):
        raise TypeError("connections.a5_associations must be callable")
    for name, provider, method in (
        ("identity_provider", identity_provider, "authenticate"),
        ("policy_provider", policy_provider, "grant"),
        ("discovery_scope", discovery_scope, "asset_ids"),
        ("reviewer_verifier", reviewer_verifier, "verify"),
        ("structure_reader", structure_reader, "read"),
        ("resource_readiness", resource_readiness, "resource"),
        ("deployment_resolver", deployment_resolver, "resolve"),
        ("confirmation_authority", confirmation_authority, "verify"),
        ("scope_authority", scope_authority, "resolve"),
        ("audit_port", audit_port, "record"),
    ):
        _require_method(name, provider, method)
    if not isinstance(c2_limits, Limits):
        raise TypeError("c2_limits must be C2 Limits")
    if cursor_key is not None and (type(cursor_key) is not bytes or len(cursor_key) < 32):
        raise ValueError("cursor_key must be at least 32 bytes")
    if projection_evidence is not None and not callable(projection_evidence):
        raise TypeError("projection_evidence must be callable")
    if version_compatibility is not None:
        _require_method("version_compatibility", version_compatibility, "check")
    if execution_references is not None:
        _require_method("execution_references", execution_references, "read")
        _require_method("version_compatibility", version_compatibility, "proof_ref")
    if annotation_verifier is not None:
        _require_method("annotation_verifier", annotation_verifier, "effective_revision")
    if responsibility_directory is not None:
        _require_method("responsibility_directory", responsibility_directory, "eligible")
    if b2 is not None:
        if not isinstance(b2, B2Dependencies) or not callable(b2.connect):
            raise TypeError("b2 must be B2Dependencies with a callable connection factory")
        _require_method("b2.reviews", b2.reviews, "read_approval")
        if b2.metric_source_reader is not None and not callable(b2.metric_source_reader):
            raise TypeError("b2.metric_source_reader must be callable")
    if fact_providers is not None and not isinstance(fact_providers, FactPortProviders):
        raise TypeError("fact_providers must be FactPortProviders")
    if b3 is not None:
        if not isinstance(b3, B3Dependencies) or not callable(b3.connect):
            raise TypeError("b3 must be B3Dependencies with a callable connection factory")
        if b2 is None:
            raise ValueError("b3 composition requires b2 for formal professional references")
        _require_method("b3.method_reviews", b3.method_reviews, "read")
        _require_method("b3.reviews", b3.reviews, "read")
        if b3.resource_effectivity is not None:
            _require_method("b3.resource_effectivity", b3.resource_effectivity, "read")
        if b3.reference_compatibility is not None:
            _require_method("b3.reference_compatibility", b3.reference_compatibility, "read")

    providers = {"identity_provider": identity_provider, "policy_provider": policy_provider}
    access = AccessControl(identity_provider, policy_provider)
    b1 = B1Service(B1Repository(connections.b1), **providers)
    semantic = B1Search(b1, annotation_verifier=annotation_verifier)
    b1_approval = B1LifecycleAdapter(b1, reviewer_verifier=reviewer_verifier)
    c1 = C1Service(C1Repository(connections.c1), **providers)
    mappings = MappingRepository(connections.a5)
    a5 = A5Service(mappings, b1=b1, c1=c1, structure=structure_reader,
                   publication_version=lambda evidence, ref: effective.resolve(evidence, ref), **providers)
    b2_service = B2Service(B2Repository(b2.connect), access=access, semantic=semantic,
                           metric_source_reader=b2.metric_source_reader) if b2 else None
    references = ReferenceReader(
        b1=b1, semantic=semantic, b2=b2_service, c1=c1,
        b3_category=(lambda kind: b3_service.for_kind(kind)) if b3 else None,
    )
    b3_service = B3Service(B3Repository(b3.connect), access=access, references=references) if b3 else None
    approvals = b1_approval
    if b3:
        approvals = AnalysisApprovals(
            b1_approval, b2_service, b32=b3_service.for_kind("B3.2"), b2_reviews=b2.reviews, b32_reviews=b3.method_reviews,
            b3=b3_service, b3_reviews=b3.reviews,
            formal=lambda evidence, use: formal.resolve(evidence, use),
        )
    elif b2:
        approvals = ProfessionalApprovals(b1_approval, b2_service, b2_reviews=b2.reviews)

    def projection_changed(asset_id):
        a4.maintain_projection(asset_id)

    notify_projection = projection_changed if projection_evidence is not None else None
    sources = ProfessionalSources(b1=b1, c1=c1, a5=a5, b2=b2_service, b3=b3_service)
    assets = AssetService(AssetRepository(connections.a123), sources, directory=responsibility_directory,
                          projection_changed=notify_projection, **providers)
    lifecycle = LifecycleService(
        LifecycleRepository(connections.a6), assets, approvals, compatibility=version_compatibility,
        projection_changed=notify_projection, **providers,
    )
    effective = EffectiveVersions(assets, lifecycle, approvals)
    formal = FormalReferences(
        assets, effective, references, resource_effectivity=b3.resource_effectivity if b3 else None,
        compatibility=b3.reference_compatibility if b3 else None,
    )
    ordinary_repository = mappings
    if connections.a5_associations is not None:
        ordinary_repository = a5_mysql.MySQLRepository(connections.a5_associations)
    ordinary = AssociationService(ordinary_repository, access=access, effective_versions=effective, semantic=semantic)
    search = SearchSources(
        b1=semantic, b2=b2_service, b3=b3_service, effective_versions=effective, access=access, formal=formal,
        ordinary=ordinary,
    )
    a4 = A4Service(
        assets, lifecycle, b1, approvals, access=access, discovery_scope=discovery_scope,
        search_sources=search, projection=MySQLProjection(connections.a4), identity_provider=identity_provider,
        projection_evidence=projection_evidence,
        cursor_key=cursor_key, b2=b2_service, b3=b3_service, formal_references=formal,
        associations=search, execution_references=execution_references, compatibility=version_compatibility,
    )
    dependencies = PublicDependencies(a5=a5, b1=b1, c1=c1, a6=lifecycle, approvals=b1_approval,
                                      readiness=resource_readiness)
    fact_ports = None
    if fact_providers is not None and b2 is not None and b2.metric_source_reader is not None:
        fact_ports = fact_providers.bind(b2_service)
    c2 = C2Service(
        MySQLRuntimeRepository(connections.c2), dependencies=dependencies,
        ontop=OntopAdapter(deployment_resolver, c2_limits), access=access, identities=identity_provider,
        confirmations=confirmation_authority, scopes=scope_authority, audit=audit_port, limits=c2_limits,
        facts=fact_ports,
    )
    return AbcProviders(_A4Consumer(a4), _C2Query(c2), c2.get_runtime_status, access.authorize,
                        lifecycle.resolve_effective, assets, b1,
                        rebuild_projection=a4.rebuild_projection if projection_evidence is not None else None,
                        c2_facts=c2.execute_verified_facts if fact_ports is not None else None)
