"""Strict editing projection for workbench 0.14.0, separate from formal B3 definitions."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .b2_model import Digest, IRI, Name, Revision, Token


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def omit_optional_values(cls, value):
        if isinstance(value, dict) and any(v is None for v in value.values()):
            raise ValueError("Omit absent fields")
        return value


class Exact(Input):
    asset_id: Token
    object_id: Token
    revision: Revision
    digest: Digest


class DraftKey(Input):
    draft_id: Token


class Scope(Input):
    domain_id: Token
    kind: Literal["B31_EXPERIENCE"]


class Search(Scope):
    query: str = Field(default="", max_length=160)
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, min_length=1, max_length=4096)
    display_status: Literal["PENDING", "EFFECTIVE", "INACTIVE"] | None = None


class Target(Input):
    source: Literal["B1"]
    domain: Token
    model: Token
    version: Token
    digest: Digest
    iri: IRI
    kind: Literal["CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY"]
    annotation_revision: Revision | None = None


class Parent(Target):
    kind: Literal["CLASS"]


Position = Literal["background", "insights", "applicability", "limitations"]


class Pick(Scope):
    position: Position
    query: str = Field(default="", max_length=160)
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, min_length=1, max_length=4096)
    parent: Parent | None = None


Text = Annotated[str, StringConstraints(min_length=1, max_length=2000)]


class Use(Input):
    ref_id: Token
    position: Position
    target: Target
    purpose: Text
    necessity: Literal["REQUIRED", "OPTIONAL"]
    mode: Literal["EXACT"]


class Masked(Input):
    ref_id: Token
    position: Position
    redacted: Literal[True]

    @model_validator(mode="before")
    @classmethod
    def only_boolean(cls, value):
        if isinstance(value, dict) and value.get("redacted") is not True:
            raise ValueError("Invalid mask")
        return value


class Words(Input):
    text: Text


class Link(Input):
    ref_id: Token


class Paragraph(Input):
    segments: list[Words | Link] = Field(min_length=1)


Paragraphs = Annotated[list[Paragraph], Field(max_length=12)]


class Body(Input):
    definition: str = Field(max_length=2000)
    summary: str = Field(max_length=2000)
    aliases: list[Annotated[str, StringConstraints(min_length=1, max_length=160)]] = Field(max_length=12)
    background: Paragraphs
    insights: Paragraphs
    applicability: Paragraphs
    limitations: Paragraphs
    sources: Paragraphs

    @classmethod
    def empty(cls):
        return cls(definition="", summary="", aliases=[], background=[], insights=[],
                   applicability=[], limitations=[], sources=[])

    def missing(self):
        fields = ("definition", "summary", "background", "applicability", "limitations", "sources", "insights")
        return tuple("content." + k for k in fields if not self._complete(getattr(self, k)))

    @staticmethod
    def _complete(value):
        if isinstance(value, str):
            return bool(value.strip())
        return bool(value) and all(any(isinstance(s, Link) or s.text.strip() for s in p.segments) for p in value)

    def positions_match(self, references):
        positions = [(s.ref_id, field) for field in ("background", "insights", "applicability", "limitations", "sources")
                     for p in getattr(self, field) for s in p.segments if isinstance(s, Link)]
        return (len({key for key, _ in positions}) == len(positions)
                and sorted(positions) == sorted((r.ref_id, r.position) for r in references))


class Create(Scope):
    name: Name
    base: Exact | None = None
    content: Body | None = None
    references: list[Use] = Field(default_factory=list, max_length=32)


class Publish(DraftKey):
    expected_draft_revision: Revision


class Save(Scope, Publish):
    name: Name
    content: Body
    references: list[Use | Masked] = Field(max_length=32)


class TermContent(Input):
    source_kind: Literal["OBJECT", "PROPERTY", "METRIC"] | None = None
    metric_asset_id: Token | None = None
    definition: str = Field(default="", max_length=2000)
    aliases: list[Name] = Field(default_factory=list, max_length=32)
    designation: Literal["DEMO", "TEST"] | None = None

    def missing(self):
        return () if self.source_kind else ("name_source",)


class ModelContent(Input):
    description: str = Field(default="", max_length=2000)
    model: Token | None = None
    version: Token | None = None
    digest: Digest | None = None

    @model_validator(mode="after")
    def exact_package(self):
        if (self.version is None) != (self.digest is None) or self.version and not self.model:
            raise ValueError("Version and digest identify one imported package")
        return self

    def missing(self):
        return tuple(k for k in ("model", "version", "digest") if not getattr(self, k))
