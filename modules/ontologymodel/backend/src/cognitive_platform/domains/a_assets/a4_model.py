"""A4 request values and the narrow read-only contracts used for aggregation."""

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Protocol

from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError

from .a123_model import AssetKind, COGNITION_CATEGORIES, TECHNICAL_TYPES, token
from .a6_model import AssetVersion, ConsumerDependency


MAX_CANDIDATES = 32  # A123 public batch limit
MAX_DISCOVERY_IDS = 2 * MAX_CANDIDATES  # opt-in complete scope, never an HTTP parameter
MAX_PAGE = 20
MAX_LINKS = 8
MAX_RESPONSE_BYTES = 65_536
OBSERVATION_SECONDS = 2.0


class A4Error(InternalCallError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class View(StrEnum):
    CONSUMER = "CONSUMER"
    GOVERNANCE = "GOVERNANCE"


class Status(StrEnum):
    EFFECTIVE = "EFFECTIVE"
    INACTIVE = "INACTIVE"
    REGISTERED = "REGISTERED"


class ContextLevel(StrEnum):
    SUMMARY = "SUMMARY"
    STANDARD = "STANDARD"
    EXECUTION_CONTEXT = "EXECUTION_CONTEXT"


def asset_key(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{32}", value) is not None


@dataclass(frozen=True)
class DiscoverQuery:
    view: View = View.CONSUMER
    domain: str | None = None
    kind: str | None = None
    category: str | None = None
    technical_type: str | None = None
    tag: str | None = None
    status: Status | None = None
    after: str | None = None
    limit: int = MAX_PAGE
    query: str | None = None
    clues: tuple[str, ...] = ()
    expanded: tuple[str, ...] = ()
    prefer_kinds: tuple[str, ...] = ()
    unit_kind: str | None = None
    include_related: bool = True
    cursor: str | None = None

    @property
    def is_search(self):
        return bool(self.query or self.clues or self.expanded or self.prefer_kinds or self.unit_kind or self.cursor
                    or not self.include_related)

    def __post_init__(self):
        if (
            type(self.view) is not View
            or self.domain is not None and not token(self.domain)
            or self.kind is not None and (type(self.kind) is not str or self.kind not in AssetKind.__members__)
            or self.category is not None and (not token(self.category) or self.category not in COGNITION_CATEGORIES)
            or self.technical_type is not None
            and (not token(self.technical_type) or self.technical_type not in TECHNICAL_TYPES)
            or self.tag is not None and not token(self.tag)
            or self.status is not None and type(self.status) is not Status
            or self.view is View.CONSUMER and self.status not in (None, Status.EFFECTIVE)
            or self.after is not None and not asset_key(self.after)
            or type(self.limit) is not int or not 1 <= self.limit <= MAX_PAGE
            or self.query is not None and not _query_text(self.query, 1024)
            or any(type(group) is not tuple or len(group) > 8
                   or not all(_query_text(term, 100) for term in group) for group in (self.clues, self.expanded))
            or type(self.prefer_kinds) is not tuple or len(self.prefer_kinds) > 8
            or not all(type(kind) is str and (kind in AssetKind.__members__
                       or re.fullmatch(r"B[23]\.[1-5]", kind)) for kind in self.prefer_kinds)
            or self.unit_kind is not None and self.unit_kind not in UNIT_KINDS
            or type(self.include_related) is not bool
            or self.cursor is not None and (type(self.cursor) is not str
                                            or re.fullmatch(r"[0-9]{1,2}\.[a-f0-9]{64}", self.cursor) is None)
            or self.is_search and (self.after is not None or self.view is not View.CONSUMER)
        ):
            raise A4Error("INVALID_REQUEST")


UNIT_KINDS = ("CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY")


def _query_text(value, limit):
    return type(value) is str and 1 <= len(value) <= limit and bool(value.strip()) and value.isprintable()


@dataclass(frozen=True)
class ExactReference:
    version: str
    digest: str
    activation_revision: int
    iri: str | None = None
    semantic_kind: str | None = None
    annotation_revision: int | None = None

    def __post_init__(self):
        if (not token(self.version) or type(self.digest) is not str
                or re.fullmatch(r"[a-f0-9]{64}", self.digest) is None
                or type(self.activation_revision) is not int or not 1 <= self.activation_revision < 2**64
                or (self.iri is None) != (self.semantic_kind is None)
                or self.iri is not None and (not _query_text(self.iri, 1024) or self.semantic_kind not in UNIT_KINDS
                                             or re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*:[^\s<>]+", self.iri) is None)
                or self.annotation_revision is not None and (
                    self.iri is None or type(self.annotation_revision) is not int
                    or not 1 <= self.annotation_revision < 2**64)):
            raise A4Error("INVALID_REQUEST")


@dataclass(frozen=True)
class ContextReference:
    asset_id: str
    exact: ExactReference | None = None
    steps: tuple[str, ...] = ()
    perspectives: tuple[str, ...] = ()

    def __post_init__(self):
        if not asset_key(self.asset_id):
            raise AuthorizationDenied()
        if (self.exact is not None and type(self.exact) is not ExactReference
                or any(type(group) is not tuple or len(group) > 12 or not all(map(token, group))
                       for group in (self.steps, self.perspectives))):
            raise A4Error("INVALID_REQUEST")


@dataclass(frozen=True)
class ContextBudget:
    units: int = 24
    relations: int = 64
    response_bytes: int = 196_608
    seconds: int = 15

    def __post_init__(self):
        if any(type(value) is not int or not 1 <= value <= maximum for value, maximum in
               ((self.units, 24), (self.relations, 64), (self.response_bytes, 196_608), (self.seconds, 15))):
            raise A4Error("INVALID_REQUEST")


@dataclass(frozen=True)
class ContextQuery:
    references: tuple[ContextReference, ...]
    level: ContextLevel = ContextLevel.STANDARD
    depth: int = 1
    include_related: bool = False
    budget: ContextBudget = ContextBudget()
    view: View = View.CONSUMER

    def __post_init__(self):
        if (type(self.references) is not tuple or not 1 <= len(self.references) <= 8
                or not all(type(ref) is ContextReference for ref in self.references)
                or type(self.level) is not ContextLevel or type(self.depth) is not int or not 0 <= self.depth <= 2
                or type(self.include_related) is not bool or type(self.budget) is not ContextBudget
                or type(self.view) is not View
                or self.view is View.GOVERNANCE and any(ref.exact is not None for ref in self.references)):
            raise A4Error("INVALID_REQUEST")


@dataclass(frozen=True)
class KnowledgeQuery(ContextQuery):
    """Internal professional read. Conditions are supplied by the trusted host, never the request."""

    include_optional: bool = False

    def __post_init__(self):
        super().__post_init__()
        if (self.level is not ContextLevel.STANDARD or self.view is not View.CONSUMER
                or type(self.include_optional) is not bool):
            raise A4Error("INVALID_REQUEST")


@dataclass(frozen=True)
class ConsumerContextQuery(ContextQuery):
    """Select the HTTP consumer policy and wire projection on the existing reader."""

    version: int = 1
    include_optional: bool = True
    resource_pins: tuple[tuple[str, int, int], ...] = ()

    def __post_init__(self):
        super().__post_init__()
        if (self.view is not View.CONSUMER or self.level is ContextLevel.EXECUTION_CONTEXT
                or type(self.version) is not int or self.version not in (1, 2)
                or type(self.include_optional) is not bool):
            raise A4Error("INVALID_REQUEST")


class A4Reader(Protocol):
    """Read-only A4 operations available to a trusted host."""

    def discover(self, evidence: object, query: DiscoverQuery = DiscoverQuery()) -> dict: ...

    def get_context(
        self, evidence: object, asset_id: str, *, level: ContextLevel = ContextLevel.SUMMARY,
        view: View = View.CONSUMER, exact: ExactReference | None = None,
    ) -> dict: ...

    def get_context_bundle(self, evidence: object, query: ContextQuery) -> dict: ...


class DiscoveryScope(Protocol):
    def asset_ids(self, evidence: object, view: View) -> tuple[str, ...]:
        """Return the complete bounded set for the caller's authorized view.

        Intersect both principals' view and A123/A6 scopes before enumeration.
        Signal unavailability when the full set cannot be safely represented.
        """
        ...


class AssociationKind(StrEnum):
    RELATED_TO = "RELATED_TO"
    SOURCE = "SOURCE"
    DEPENDS_ON = "DEPENDS_ON"


@dataclass(frozen=True)
class DirectAssociation:
    source_asset_id: str
    kind: AssociationKind
    target_asset_id: str


class DirectAssociations(Protocol):
    def read_direct(self, evidence: object, asset_id: str, *, limit: int) -> tuple[DirectAssociation, ...]:
        """Return a bounded, authorized projection from the A5 association authority."""
        ...


@dataclass(frozen=True)
class ExecutionConfigRef:
    asset_id: str
    mapping_id: str
    revision: int
    digest: str

    def __post_init__(self):
        if (not asset_key(self.asset_id) or not token(self.mapping_id)
                or type(self.revision) is not int or not 1 <= self.revision < 2**63
                or type(self.digest) is not str
                or re.fullmatch(r"[a-f0-9]{64}", self.digest) is None):
            raise A4Error("INVALID_REQUEST")


@dataclass(frozen=True)
class ExecutionCandidate:
    version: AssetVersion
    dependency: ConsumerDependency
    evidence_id: str | None = None
    config_ref: ExecutionConfigRef | None = None


class ExecutionReferences(Protocol):
    def read(self, evidence: object, version: AssetVersion) -> ExecutionCandidate | None:
        """Read a current authorized BE-08 dependency and an optional existing evidence ID.

        Any evidence ID must be verified against the exact dependency, version,
        and caller's evidence-read scope. This operation is read-only.
        """
        ...
