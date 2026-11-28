"""Define the values shared by BE-06 callers, services, and storage.

Professional keys and subject references carry validation and G1 scope rules.
Services return immutable asset, preview, and history records.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import re
from urllib.parse import quote

from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError


class AssetError(InternalCallError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class DuplicateBinding(AssetError):
    def __init__(self):
        super().__init__("WRITE_CONFLICT")


class AssetKind(Enum):
    B1_MODEL = ("B1", "MODEL")
    B2_TERM = ("B2", "TERM")
    B2_METRIC = ("B2", "METRIC")
    B2_RULE = ("B2", "RULE")
    B31_EXPERIENCE = ("B3", "EXPERIENCE")
    B32_METHOD = ("B3", "ANALYSIS_METHOD")
    B33_JUDGMENT = ("B3", "JUDGMENT")
    B34_DECISION = ("B3", "DECISION_LOGIC")
    B35_ACTION = ("B3", "ACTION_KNOWLEDGE")
    C1_RESOURCE = ("C1", "DATA_RESOURCE")
    A5_MAPPING = ("A5", "MAPPING")


B2_TYPES = {kind: kind.name for kind in AssetKind if kind.value[0] == "B2"}
B3_TYPES = {
    AssetKind.B31_EXPERIENCE: "B3.1", AssetKind.B32_METHOD: "B3.2", AssetKind.B33_JUDGMENT: "B3.3",
    AssetKind.B34_DECISION: "B3.4", AssetKind.B35_ACTION: "B3.5",
}


def token(value):
    return type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", value) is not None


_SECRET = re.compile(
    r"(?:password|passwd|pwd|secret|token|api[-_ ]?key|authorization)\s*[:=]"
    r"|[A-Za-z][A-Za-z0-9+.-]*://[^\s/@]+@[^\s/]+"
    r"|-----BEGIN [^-]*PRIVATE KEY-----|\bBearer\s+\S+",
    re.IGNORECASE,
)


def text(value, maximum, *, optional=False):
    if (type(value) is not str or len(value) > maximum or (not optional and not value.strip())
            or _SECRET.search(value) or any((ord(char) < 32 and char not in "\t\n")
                                           or 0xD800 <= ord(char) <= 0xDFFF for char in value)):
        raise AssetError("INVALID_INPUT")
    return value.strip()


@dataclass(frozen=True)
class ProfessionalRef:
    kind: AssetKind
    object_id: str
    domain: str = ""

    def validate(self):
        if not isinstance(self.kind, AssetKind) or not token(self.object_id):
            raise AuthorizationDenied()
        if self.kind is AssetKind.B1_MODEL:
            if not token(self.domain) or ".." in self.domain or ".." in self.object_id:
                raise AuthorizationDenied()
        elif self.domain != "":
            raise AuthorizationDenied()
        if self.kind is AssetKind.C1_RESOURCE and "+" in self.object_id:
            raise AuthorizationDenied()

    def scope(self):
        module, object_type = self.kind.value
        key = f"{self.domain}/{self.object_id}" if self.domain else self.object_id
        return f"a1/ref/{module}/{object_type}/{key}"


COGNITION_CATEGORIES = frozenset({"B1", "B2", "B3"})
TECHNICAL_TYPES = frozenset({
    "SEMANTIC_MODEL", "RELATIONAL", "GRAPH", "DOCUMENT", "RELATIONAL_MAPPING", "PROPERTY_GRAPH_MAPPING",
    *B2_TYPES.values(),
    *(kind.name for kind in B3_TYPES),
})


@dataclass(frozen=True)
class Metadata:
    name: str
    description: str = ""
    business_domains: tuple[str, ...] = ()
    cognition_categories: tuple[str, ...] = ()
    technical_types: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class SubjectRef:
    kind: str
    subject: str = field(repr=False)

    def scope(self):
        try:
            subject = text(self.subject, 160)
        except AssetError:
            raise AssetError("INVALID_SUBJECT") from None
        if (self.kind not in ("USER", "GROUP") or subject != self.subject
                or any(char.isspace() or ord(char) == 127 for char in subject)):
            raise AssetError("INVALID_SUBJECT")
        return f"a3/subject/{self.kind}/{quote(subject, safe='')}"


@dataclass(frozen=True)
class Responsibility:
    owner: SubjectRef
    maintainer: SubjectRef | None = None


@dataclass(frozen=True)
class Actor:
    user_digest: str
    client_kind: str | None = None
    client_digest: str | None = None


@dataclass(frozen=True)
class ProfessionalSnapshot:
    ref: ProfessionalRef
    title: str
    technical_type: str
    source_revision: int | None = None


@dataclass(frozen=True)
class RegistrationPreview:
    proposed_metadata: Metadata
    existing_asset_id: str | None
    missing_fields: tuple[str, ...]


@dataclass(frozen=True)
class Asset:
    asset_id: str
    snapshot: ProfessionalSnapshot
    verified_at: datetime
    created_at: datetime
    registered_by: Actor
    metadata: Metadata
    responsibility: Responsibility
    snapshot_revision: int = 1
    metadata_revision: int = 1
    responsibility_revision: int = 1


@dataclass(frozen=True)
class ResponsibilityChange:
    revision: int
    previous: Responsibility | None
    current: Responsibility
    actor: Actor
    changed_at: datetime
    reason: str
