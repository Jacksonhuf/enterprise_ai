"""C1 metadata inputs. Connection secrets and executable locators are outside this schema."""

from dataclasses import dataclass, field
from datetime import datetime
import re

from cognitive_platform.shared.errors import InternalCallError


class C1Error(InternalCallError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
_CREDENTIAL = re.compile(r"[A-Z][A-Z0-9_.-]{0,95}")
_LOCATOR = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*")
_SECRET = re.compile(
    r"(?:password|passwd|pwd|secret|token|api[-_ ]?key|authorization)\s*[:=]"
    r"|[A-Za-z][A-Za-z0-9+.-]*://[^\s/@]+@[^\s/]+"
    r"|-----BEGIN [^-]*PRIVATE KEY-----|\bBearer\s+\S+", re.IGNORECASE,
)


def valid_id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def text(value, maximum, *, optional=False):
    if optional and value is None:
        return
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(ord(char) < 32 and char not in "\t\n" for char in value)
            or _SECRET.search(value)):
        raise C1Error("INVALID_INPUT")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise C1Error("INVALID_INPUT") from None


def _physical_name(value, *, optional=False):
    if optional and value is None:
        return
    text(value, 128)
    if any(char in value for char in "/\\:@?&#=;\t\n"):
        raise C1Error("INVALID_INPUT")


def _locator(value):
    if not isinstance(value, str) or len(value) > 512 or not _LOCATOR.fullmatch(value):
        raise C1Error("INVALID_INPUT")


@dataclass(frozen=True)
class DataSource:
    source_id: str
    kind: str
    title: str
    host: str | None = None
    port: int | None = None
    credential_ref: str | None = field(default=None, repr=False)

    def validate(self):
        if not valid_id(self.source_id) or self.kind not in ("MYSQL", "NEO4J", "DOCUMENT"):
            raise C1Error("INVALID_INPUT")
        text(self.title, 160)
        if self.kind != "DOCUMENT" or self.host is not None or self.port is not None:
            if (not isinstance(self.host, str) or not _HOST.fullmatch(self.host)
                    or type(self.port) is not int or not 1 <= self.port <= 65535):
                raise C1Error("INVALID_INPUT")
        if self.credential_ref is not None and (
                not isinstance(self.credential_ref, str) or not _CREDENTIAL.fullmatch(self.credential_ref)):
            raise C1Error("INVALID_INPUT")


@dataclass(frozen=True)
class ColumnComment:
    column: str
    comment: str


@dataclass(frozen=True)
class Relational:
    database: str
    object_name: str
    object_type: str
    supply_mode: str
    schema: str | None = None
    table_comment: str | None = None
    column_comments: tuple[ColumnComment, ...] = ()
    comments_observed_at: str | None = None
    description: str | None = None

    def validate(self):
        _physical_name(self.database)
        _physical_name(self.object_name)
        _physical_name(self.schema, optional=True)
        if self.object_type not in ("TABLE", "VIEW") or self.supply_mode not in ("HELD", "REFERENCED"):
            raise C1Error("INVALID_INPUT")
        text(self.table_comment, 2048, optional=True)
        text(self.description, 2000, optional=True)
        if (type(self.column_comments) is not tuple or len(self.column_comments) > 128
                or any(type(column) is not ColumnComment for column in self.column_comments)):
            raise C1Error("INVALID_INPUT")
        for column in self.column_comments:
            _physical_name(column.column)
            text(column.comment, 1024)
        if len({column.column for column in self.column_comments}) != len(self.column_comments):
            raise C1Error("INVALID_INPUT")
        if self.table_comment is not None or self.column_comments:
            try:
                if datetime.fromisoformat(self.comments_observed_at).utcoffset() is None:
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                raise C1Error("INVALID_COMMENT_SNAPSHOT") from None
        elif self.comments_observed_at is not None:
            raise C1Error("INVALID_COMMENT_SNAPSHOT")


@dataclass(frozen=True)
class Graph:
    database: str
    subgraph: str | None = None
    load_batch_id: str | None = None
    supply_mode: str | None = None
    description: str | None = None

    def validate(self):
        _physical_name(self.database)
        _physical_name(self.subgraph, optional=True)
        text(self.description, 2000, optional=True)
        if self.supply_mode not in (None, "REFERENCED", "HELD"):
            raise C1Error("INVALID_INPUT")
        if self.load_batch_id is not None and not valid_id(self.load_batch_id):
            raise C1Error("INVALID_INPUT")


@dataclass(frozen=True)
class Document:
    storage_key: str
    summary: str | None = None
    external_id: str | None = None
    document_type: str | None = None
    author: str | None = None

    def validate(self):
        _locator(self.storage_key)
        text(self.summary, 2000, optional=True)
        _physical_name(self.external_id, optional=True)
        text(self.document_type, 80, optional=True)
        text(self.author, 160, optional=True)


@dataclass(frozen=True)
class Derivative:
    kind: str
    document_id: str
    storage_key: str

    def validate(self):
        if self.kind not in ("CHUNK", "VECTOR", "INDEX") or not valid_id(self.document_id):
            raise C1Error("INVALID_INPUT")
        _locator(self.storage_key)


@dataclass(frozen=True)
class Origin:
    resource_id: str
    batch_id: str | None = None


@dataclass(frozen=True)
class DataResource:
    resource_id: str
    source_id: str
    title: str
    location: Relational | Graph | Document | Derivative
    origins: tuple[Origin, ...] = ()

    @property
    def kind(self):
        if type(self.location) is Derivative:
            return self.location.kind
        return {Relational: "RELATIONAL", Graph: "GRAPH", Document: "DOCUMENT"}[type(self.location)]

    def validate(self):
        if (not valid_id(self.resource_id) or not valid_id(self.source_id)
                or type(self.location) not in (Relational, Graph, Document, Derivative)
                or type(self.origins) is not tuple or len(self.origins) > 32):
            raise C1Error("INVALID_INPUT")
        text(self.title, 160)
        self.location.validate()
        if type(self.location) is Derivative and self.location.document_id == self.resource_id:
            raise C1Error("INVALID_ASSOCIATION")
        for origin in self.origins:
            if (type(origin) is not Origin or not valid_id(origin.resource_id)
                    or (origin.batch_id is not None and not valid_id(origin.batch_id))):
                raise C1Error("INVALID_INPUT")
            if origin.resource_id == self.resource_id:
                raise C1Error("INVALID_ASSOCIATION")
        if len({origin.resource_id for origin in self.origins}) != len(self.origins):
            raise C1Error("INVALID_ASSOCIATION")
