"""Strict C1 workbench requests and trusted graph inventory format."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
Revision = Annotated[int, Field(gt=0, lt=2**64 - 1)]
Name = Annotated[str, Field(min_length=1, max_length=160)]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class CatalogQuery(Input):
    section: Literal["sources", "resources"]
    source_id: Id | None = None
    kind: Literal["MYSQL", "NEO4J", "DOCUMENT", "GRAPH", "RELATIONAL"] | None = None
    query: Name | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class SourceKey(Input):
    source_id: Id
    source_revision: Revision


class SourceForm(Input):
    source_id: Id
    kind: Literal["MYSQL", "NEO4J", "DOCUMENT"]
    title: Name
    host: str | None = None
    port: int | None = None
    credential_ref: str | None = None
    expected_revision: Revision | None = None


class SourceState(SourceKey):
    enabled: bool


class Tables(SourceKey):
    database: Name


class ResourceKey(SourceKey):
    resource_id: Id
    resource_revision: Revision


class Selection(ResourceKey):
    digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class RelationForm(Input):
    database: str
    object_name: str
    object_type: Literal["TABLE", "VIEW"]
    supply_mode: Literal["HELD", "REFERENCED"]
    schema_name: str | None = Field(default=None, alias="schema")
    description: str | None = None


class GraphForm(Input):
    database: str
    subgraph: Name
    load_batch_id: Id | None = None
    supply_mode: Literal["HELD", "REFERENCED"] | None = None
    description: str | None = None


class DocumentForm(Input):
    storage_key: str
    summary: str | None = None
    external_id: str | None = None
    document_type: str | None = None
    author: str | None = None


class OriginForm(Input):
    resource_id: Id
    batch_id: Id | None = None


class ResourceForm(SourceKey):
    resource_id: Id
    title: Name
    location: RelationForm | GraphForm | DocumentForm
    origins: list[OriginForm] = Field(max_length=32)
    expected_revision: Revision | None = None


class Node(Input):
    label: Name
    keys: list[Name] = Field(min_length=1, max_length=32)
    properties: list[Name] = Field(max_length=512)


class Edge(Input):
    start: Name
    relationship: Name
    end: Name
    properties: list[Name] = Field(max_length=512)


class GraphManifest(ResourceKey):
    load_batch_id: Id
    nodes: list[Node] = Field(min_length=1, max_length=256)
    edges: list[Edge] = Field(max_length=512)
