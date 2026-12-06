"""C2 runtime records and the bounded provider contract."""

from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
import json
from math import isfinite
from typing import Annotated, Literal, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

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
