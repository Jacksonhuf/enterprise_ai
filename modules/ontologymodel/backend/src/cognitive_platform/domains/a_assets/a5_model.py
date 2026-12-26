"""A5 candidate configuration; no SQL text or platform lifecycle state."""

from dataclasses import dataclass, field
from hashlib import sha256
import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from cognitive_platform.shared.errors import InternalCallError


Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")]
Name = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
IRI = Annotated[str, StringConstraints(max_length=1024, pattern=r"^[A-Za-z][A-Za-z0-9+.-]*:[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+$")]
Scalar = Literal["string", "integer", "decimal", "boolean", "date", "dateTime", "time"]


class A5Error(InternalCallError):
    def __init__(self, code, diagnostics=()):
        self.code = code
        self.diagnostics = tuple(diagnostics)
        super().__init__(code)


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, revalidate_instances="always")


class Anchor(Record):
    domain: Token
    model: Token
    version: Token
    digest: Digest


class Resource(Record):
    resource_id: Token
    source_id: Token
    revision: Annotated[int, Field(gt=0)]
    source_revision: Annotated[int, Field(gt=0)]


class Association(Record):
    kind: Literal["SOURCE", "REFERENCE", "DEPENDENCY"]
    resource_id: Token


class Item(Record):
    item_id: Token
    iri: IRI
    source_note: Annotated[str, Field(max_length=512)] = ""


class ClassItem(Item):
    kind: Literal["CLASS"] = "CLASS"
    resource_id: Token
    keys: Annotated[tuple[Name, ...], Field(min_length=1, max_length=8)]
    template: Annotated[str, Field(max_length=512)]


class DataItem(Item):
    kind: Literal["DATA_PROPERTY"] = "DATA_PROPERTY"
    subject: Token
    column: Name
    datatype: Scalar
    conversion: Literal["IDENTITY", "INT01_BOOLEAN"] = "IDENTITY"
    equals: tuple[Name, Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]] | None = None


class ObjectItem(Item):
    kind: Literal["OBJECT_PROPERTY"] = "OBJECT_PROPERTY"
    subject: Token
    object: Token
    via: Token
    subject_columns: Annotated[tuple[Name, ...], Field(min_length=1, max_length=8)]
    object_columns: Annotated[tuple[Name, ...], Field(min_length=1, max_length=8)]


class GraphImport(Record):
    source_manifest: Annotated[str, Field(min_length=1, max_length=256)]
    fingerprint: Digest
    format_version: Token
    compatibility: Literal["UNVERIFIED", "DECLARED_COMPATIBLE", "INCOMPATIBLE"] = "UNVERIFIED"


GraphName = Annotated[str, StringConstraints(min_length=1, max_length=160, pattern=r"^[\p{L}_][\p{L}\p{N}_.-]*$")]


class GraphEndpoint(Record):
    iri: IRI
    label: GraphName
    keys: Annotated[tuple[GraphName, ...], Field(min_length=1, max_length=32)]


class GraphField(Record):
    owner: Literal["START", "END", "EDGE"]
    name: GraphName
    datatype: Literal["string", "integer", "decimal", "date"]
    iri: IRI | None = None


class GraphDetail(Record):
    manifest_digest: Digest
    load_batch_id: Token
    start: GraphEndpoint
    end: GraphEndpoint
    predicate: IRI
    relationship: GraphName
    direction: Literal["OUT", "IN"]
    fields: Annotated[tuple[GraphField, ...], Field(max_length=256)] = ()


class Candidate(Record):
    name: Annotated[str, Field(min_length=1, max_length=160)]
    description: Annotated[str, Field(max_length=2048)] = ""
    kind: Literal["RELATIONAL", "PROPERTY_GRAPH"]
    b1: Anchor
    resources: Annotated[tuple[Resource, ...], Field(min_length=1, max_length=32)]
    associations: Annotated[tuple[Association, ...], Field(max_length=96)] = ()
    items: Annotated[tuple[Annotated[ClassItem | DataItem | ObjectItem, Field(discriminator="kind")], ...],
                           Field(max_length=256)] = ()
    source_note: Annotated[str, Field(max_length=512)] = ""
    review_note: Annotated[str, Field(max_length=512)] = ""
    graph_import: GraphImport | None = None
    # Omit an absent extension to preserve every historical candidate digest.
    graph: GraphDetail | None = Field(default=None, exclude_if=lambda value: value is None)


class Diagnostic(Record):
    code: str
    item_id: str | None = None


class Snapshot(Record):
    mapping_id: Token
    revision: int
    candidate: Candidate
    members: tuple[tuple[str, Digest], ...]
    user: str = Field(repr=False)
    client: str | None = Field(repr=False)
    recorded_at: str
    structure_digest: Digest | None
    static_status: Literal["PASSED"] = "PASSED"
    diagnostics: tuple[Diagnostic, ...]
    status: Literal["CANDIDATE"] = "CANDIDATE"


class FormalRevision(Record):
    mapping_id: Token
    revision: Annotated[int, Field(gt=0)]
    generation: Annotated[int, Field(gt=0)]
    status: Literal["PUBLISHED", "REVOKED"]

    @property
    def approval_ref(self):
        return f"a5.release.{self.mapping_id}.{self.generation}"


def candidate_digest(candidate):
    canonical = json.dumps(candidate.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode()).hexdigest()


def publication_owner(context):
    principals = [(principal.kind.value, principal.subject) for principal in (context.user, context.client) if principal]
    return sha256(json.dumps([context.source, context.mode.value, principals]).encode()).hexdigest()


@dataclass(frozen=True)
class PublicationOperation:
    operation_id: str
    owner_ref: str
    mapping_id: str
    revision: int
    expected_generation: int
    mapping_digest: str
    details: str


@dataclass(frozen=True)
class PublicationRecord:
    owner_ref: str
    details: str
    published: bool = False
    finished: bool = False
    failure_code: str | None = None


@dataclass(frozen=True)
class RelationStructure:
    source_id: str
    source_revision: int
    resource_id: str
    revision: int
    database: str
    table: str
    columns: tuple[tuple[str, Scalar | Literal["unsupported"]], ...]


@dataclass(frozen=True)
class DerivationInput:
    snapshot: Snapshot
    relations: tuple[RelationStructure, ...]
    members: tuple[tuple[str, bytes, str], ...] = field(repr=False)


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", value) is not None
