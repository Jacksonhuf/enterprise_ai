"""C2 runtime records and the bounded provider contract."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
import json
from math import isfinite
from typing import Annotated, Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from cognitive_platform.domains.b_cognition.b2_model import B2Reference, MetricResourceRef, MetricSlice, literal_valid
from cognitive_platform.shared.errors import InternalCallError
from cognitive_platform.shared.security_context import SecurityContext


Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Ref = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/+-]{0,191}$")]
IRI = Annotated[str, StringConstraints(max_length=1024,
    pattern=r"^(urn:|https?://)[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+$")]
Revision = Annotated[int, Field(gt=0, lt=2**63)]
OperationId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True).encode()).hexdigest()


class C2Error(InternalCallError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, revalidate_instances="always")


class RuntimeKey(Record):
    asset_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    mapping_id: Token


class ConfigRef(Record):
    key: RuntimeKey
    revision: Revision
    digest: Digest


class RuntimePointer(Record):
    current: ConfigRef | None
    last_revision: Annotated[int, Field(ge=0, lt=2**63)]


class PublicationGuard(Record):
    operation_id: OperationId
    before: RuntimePointer
    mapping_revision: Revision
    mapping_digest: Digest
    approval_ref: Ref


class PublicationPreparation(Record):
    operation_id: OperationId
    expected_current: ConfigRef | None


class ResourceRef(Record):
    resource_id: Token
    revision: Revision
    availability_ref: Ref


class Dependencies(Record):
    key: RuntimeKey
    lifecycle_revision: Revision
    review_revision: Revision
    review_ref: Ref
    model_domain: Token
    model_id: Token
    model_version: Token
    model_digest: Digest
    mapping_revision: Revision
    mapping_digest: Digest
    mapping_approval_ref: Ref
    structure_digest: Digest
    source_id: Token
    source_revision: Revision
    resources: tuple[ResourceRef, ...]
    connection_digest: Digest


class QueryTerm(Record):
    item: Token
    iri: IRI
    subject: Token
    predicate_kind: Literal["CLASS", "DATA_PROPERTY", "OBJECT_PROPERTY"]
    target: Token | None = None


class Configuration(Record):
    ref: ConfigRef
    dependencies: Dependencies
    generator: Token
    obda_digest: Digest
    ontology_digest: Digest
    terms: tuple[QueryTerm, ...]
    obda: str = Field(repr=False)
    ontology: bytes = Field(repr=False)


class Binding(Record):
    config: ConfigRef
    validation_ref: Ref
    instance_ref: Ref
    ontop_version: Token
    readonly_identity_ref: Ref
    scope_proof_ref: Ref | None = None


class RuntimeStatus(Record):
    ref: ConfigRef
    dependencies: Dependencies
    generator: Token
    obda_digest: Digest
    ontology_digest: Digest
    status: Literal["PREPARED", "FAILED", "VALIDATED", "ACTIVE", "SUPERSEDED", "STALE", "INVALIDATED"]
    reason: Token | None = None
    binding: Binding | None = None
    activation_event_ref: Ref | None = None
    transition_event_ref: Ref | None = None
    publication: PublicationPreparation | None = None


class Query(Record):
    object_item: Token
    field_item: Token | None = None
    subject: IRI | None = None
    operation: Literal["LIST", "COUNT"] = "LIST"
    descending: bool = False
    limit: Revision | None = None
    offset: Annotated[int, Field(ge=0, lt=2**63)] = 0


class QueryRequest(Record):
    config: ConfigRef
    call_id: Ref
    query: Query


@dataclass(frozen=True)
class Scope:
    request: QueryRequest
    context: SecurityContext = field(repr=False)
    scope_ref: str
    expires_at: datetime
    subjects: tuple[str, ...] = field(repr=False)
    objects: tuple[str, ...] = field(default=(), repr=False)
    # Only the trusted authority can certify complete registration for this exact read.
    batch_ref: str | None = None
    coverage_ref: str | None = None

    def same_access(self, other):
        return (self.scope_ref == other.scope_ref and self.context == other.context
                and self.subjects == other.subjects and self.objects == other.objects
                and self.batch_ref == other.batch_ref and self.coverage_ref == other.coverage_ref)


class ScopeAuthority(Protocol):
    def resolve(self, evidence: object, context: SecurityContext, request: QueryRequest) -> Scope | None: ...


class TermValue(Record):
    type: Literal["uri", "literal"]
    value: str = Field(repr=False)
    datatype: IRI | None = None
    language: Annotated[str, StringConstraints(pattern=r"^[A-Za-z]+(?:-[A-Za-z0-9]+)*$",
                                               max_length=63)] | None = None


class QueryResult(Record):
    call_id: Ref
    status: Literal["OK"] = "OK"
    config: RuntimeStatus
    scope_ref: Ref
    rows: tuple[dict[str, TermValue], ...] = Field(repr=False)
    has_more: bool
    submitted_sparql_digest: Digest | None = None


class QueryProvider(Protocol):
    def execute_semantic_query(self, evidence: object, request: QueryRequest) -> QueryResult: ...


def result_context_digest(context: SecurityContext) -> str:
    """Bind evidence to an authenticated delegated context without storing its raw identifiers."""
    return digest((context.source, context.user.subject, context.client.kind.value, context.client.subject))


class ReviewedResultRequest(Record):
    """Internal RESULT selector. Approval, physical access and evidence are resolved server-side."""

    config: ConfigRef
    call_id: Ref
    metric: B2Reference
    binding_id: Token
    requested_slice: MetricSlice = Field(repr=False)

    @field_validator("metric")
    @classmethod
    def metric_reference(cls, metric):
        if metric.kind != "METRIC":
            raise ValueError("expected a metric reference")
        return metric

    @field_validator("requested_slice")
    @classmethod
    def canonical_slice(cls, requested):
        args = requested.arguments
        if (requested.start >= requested.end or len({arg.name for arg in args}) != len(args)
                or not all(literal_valid(arg) for arg in args)):
            raise ValueError("invalid result slice")
        return requested.model_copy(update={"arguments": tuple(sorted(args, key=lambda arg: arg.name))})

    @property
    def slice_digest(self):
        data = self.requested_slice.model_dump(mode="json")
        if self.requested_slice.observed_at is not None:
            data["observed_at"] = self.requested_slice.observed_at.astimezone(UTC).isoformat()
        return digest(data)

    @property
    def request_digest(self):
        return digest({**self.model_dump(mode="json", exclude={"requested_slice"}),
                       "slice_digest": self.slice_digest})


class MaterializedResultTarget(Record):
    resource: MetricResourceRef
    mapping_release_ref: Ref
    mapping_digest: Digest
    result_key: Ref
    batch_ref: Ref


class ReviewedResultApproval(Record):
    """Verified source lineage and approved binding, independently resolved for this request."""

    request_digest: Digest
    context_digest: Digest
    review_ref: Ref
    target: MaterializedResultTarget = Field(repr=False)
    contribution_ref: Ref
    contribution_scopes: Annotated[frozenset[Ref], Field(min_length=1)] = Field(repr=False)
    value_digest: Digest
    valid_from: AwareDatetime
    valid_until: AwareDatetime


# Keep the materialized decimal's lexical precision; C2 does not evaluate or round it.
MaterializedValue = Annotated[str, StringConstraints(max_length=128, pattern=r"^-?[0-9]+(\.[0-9]+)?$")]


class MaterializedResultRow(Record):
    target: MaterializedResultTarget = Field(repr=False)
    metric: B2Reference
    slice_digest: Digest
    value: MaterializedValue = Field(repr=False)


class MaterializedResultRead(Record):
    """Actual read metadata from the bounded reader, with no truncated or paged success."""

    request_digest: Digest
    context_digest: Digest
    deployment_digest: Digest
    contribution_ref: Ref
    read_ref: Ref
    observed_at: AwareDatetime
    complete: Literal[True]
    rows: Annotated[tuple[MaterializedResultRow, ...], Field(max_length=2)] = Field(repr=False)


class ResultEvidence(Record):
    call_id: Ref
    request_digest: Digest
    context_digest: Digest
    config: ConfigRef
    deployment_digest: Digest
    review_ref: Ref
    contribution_ref: Ref
    approval_digest: Digest
    read_ref: Ref
    observed_at: AwareDatetime
    value_digest: Digest


class ResultEvidenceReceipt(Record):
    ref: Ref
    event: ResultEvidence


class ReviewedResult(Record):
    value: MaterializedValue = Field(repr=False)
    evidence_ref: Ref


class ReviewedResultPorts(Protocol):
    """Opt-in composition of independently owned review, read and receipt authorities."""

    def resolve(self, evidence: object, context: SecurityContext,
                request: ReviewedResultRequest) -> ReviewedResultApproval | None:
        """Reverify the effective metric, exact slice, binding and complete immutable lineage."""
        ...

    def read(self, evidence: object, context: SecurityContext, request: ReviewedResultRequest,
             target: MaterializedResultTarget, binding: Binding, *, timeout: float) -> MaterializedResultRead:
        """Read only the approved key/batch through the bound Ontop deployment under the budget.

        Attest actual row/lineage and deployment independently of the requested target.
        Raise TimeoutError if the bounded read cannot finish in time.
        """
        ...

    def record(self, evidence: object, context: SecurityContext, event: ResultEvidence) -> ResultEvidenceReceipt:
        """Atomically bind the call ID to this event, rejecting reuse for a different request or read."""
        ...


@dataclass(frozen=True)
class Limits:
    timeout: float
    rows: int
    response_bytes: int
    max_offset: int
    scope_iris: int

    def __post_init__(self):
        if (type(self.timeout) not in (int, float) or not isfinite(self.timeout) or self.timeout <= 0
                or any(type(value) is not int or value <= 0 for value in
                       (self.rows, self.response_bytes, self.max_offset, self.scope_iris))):
            raise ValueError("C2 limits must be positive")


class ActivationConfirmation(Record):
    config: ConfigRef
    expected_current: ConfigRef | None
    actor_ref: Ref
    confirmation_ref: Ref
    operation_id: OperationId | None = None
    expires_at: AwareDatetime | None = None


class ConfirmationAuthority(Protocol):
    def verify(self, evidence: object, config: ConfigRef, expected_current: ConfigRef | None,
               confirmation: object) -> ActivationConfirmation | None: ...


class AuditEvent(Record):
    kind: Token
    config: ConfigRef
    dependency_digest: Digest
    actor_ref: Ref | None = None
    call_id: Ref | None = None
    reference: Ref | None = None
    reason: Token | None = None


class AuditReceipt(Record):
    ref: Ref
    event: AuditEvent


class AuditPort(Protocol):
    def record(self, evidence: object, event: AuditEvent) -> AuditReceipt: ...
