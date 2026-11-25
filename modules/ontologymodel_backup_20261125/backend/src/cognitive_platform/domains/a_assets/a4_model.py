"""A4 request values and the narrow read-only contracts used for aggregation."""

from dataclasses import dataclass
from enum import StrEnum
import re
from typing import Protocol

from cognitive_platform.shared.errors import InternalCallError

from .a123_model import COGNITION_CATEGORIES, TECHNICAL_TYPES, token
from .a6_model import AssetVersion, ConsumerDependency


MAX_CANDIDATES = 32  # A123 public batch limit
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

    def __post_init__(self):
        if (
            type(self.view) is not View
            or self.domain is not None and not token(self.domain)
            or self.kind is not None and self.kind not in ("B1_MODEL", "C1_RESOURCE", "A5_MAPPING")
            or self.category is not None and (not token(self.category) or self.category not in COGNITION_CATEGORIES)
            or self.technical_type is not None
            and (not token(self.technical_type) or self.technical_type not in TECHNICAL_TYPES)
            or self.tag is not None and not token(self.tag)
            or self.status is not None and type(self.status) is not Status
            or self.view is View.CONSUMER and self.status not in (None, Status.EFFECTIVE)
            or self.after is not None and not asset_key(self.after)
            or type(self.limit) is not int or not 1 <= self.limit <= MAX_PAGE
        ):
            raise A4Error("INVALID_REQUEST")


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
class ExecutionCandidate:
    version: AssetVersion
    dependency: ConsumerDependency
    evidence_id: str | None = None


class ExecutionReferences(Protocol):
    def read(self, evidence: object, version: AssetVersion) -> ExecutionCandidate | None:
        """Read a current authorized BE-08 dependency and an optional existing evidence ID.

        Any evidence ID must be verified against the exact dependency, version,
        and caller's evidence-read scope. This operation is read-only.
        """
        ...
