"""Versioned professional search content supplied to A4."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ContentSection:
    kind: str
    text: str
    source: str
    language: str | None = None


@dataclass(frozen=True)
class SemanticUnit:
    iri: str
    kinds: tuple[str, ...]
    domains: tuple[str, ...] = ()
    ranges: tuple[str, ...] = ()
    superclasses: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProfessionalContent:
    professional_type: str
    object_id: str
    version: str
    digest: str
    domain: str
    sections: tuple[ContentSection, ...]
    unit: SemanticUnit | None = None
    annotation_revision: int | None = None
