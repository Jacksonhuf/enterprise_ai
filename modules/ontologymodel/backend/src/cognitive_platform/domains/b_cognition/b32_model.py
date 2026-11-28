"""Versioned analysis knowledge, including the locations of declared dependencies."""

from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from cognitive_platform.shared.errors import InternalCallError

from .b2_model import B1Reference, B2Reference, Definition as B2Definition, Description, Digest, IRI, Name, Record, Revision, Token


class B32Error(InternalCallError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class SemanticReference(Record):
    source: Literal["B1"] = "B1"
    domain: Token
    model: Token
    version: Token
    digest: Digest
    iri: IRI | None = None
    kind: Literal["CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY"] | None = None
    annotation_revision: Revision | None = None

    @model_validator(mode="after")
    def unit_selector(self):
        if (self.iri is None) != (self.kind is None) or self.iri is None and self.annotation_revision is not None:
            raise ValueError("Invalid semantic selector")
        return self

    def unit(self):
        return B1Reference(domain=self.domain, model=self.model, version=self.version, digest=self.digest,
                           iri=self.iri, kind=self.kind) if self.iri is not None else None


class ResourceReference(Record):
    source: Literal["C1"] = "C1"
    resource_id: Token
    revision: Revision
    kind: Literal["RELATIONAL", "GRAPH", "DOCUMENT"]


B3Kind = Literal["B3.1", "B3.2", "B3.3", "B3.4", "B3.5"]


class B3Reference(Record):
    source: Literal["B3"] = "B3"
    kind: B3Kind
    object_id: Token
    revision: Revision
    digest: Digest


Target = Annotated[SemanticReference | B2Reference | ResourceReference | B3Reference, Field(discriminator="source")]
Necessity = Literal["REQUIRED", "CONDITIONAL", "OPTIONAL"]
Notes = Annotated[tuple[Description, ...], Field(max_length=12)]


class ReferenceUse(Record):
    target: Target
    position: Token = "method"
    purpose: Description
    necessity: Necessity = "REQUIRED"
    mode: Literal["LATEST_COMPATIBLE", "EXACT"] = "LATEST_COMPATIBLE"
    condition: Description | None = Field(default=None, exclude_if=lambda value: value is None)


class Perspective(Record):
    id: Token
    name: Name
    description: Description
    focus: Notes = ()
    condition: Description | None = None


class Step(Record):
    id: Token
    perspective: Token
    order: Annotated[int, Field(ge=1, le=1000)]
    objective: Description
    method: Description
    description: Description
    necessity: Necessity
    condition: Description | None = None
    prerequisites: Annotated[tuple[Token, ...], Field(max_length=12)] = ()
    inputs: Notes = ()
    outputs: Notes = ()


class Definition(Record):
    name: Name
    domain: Token
    definition: Description
    summary: Description
    designation: Literal["DEMO", "TEST"] | None = None
    aliases: Annotated[tuple[Name, ...], Field(max_length=12)] = ()
    objectives: Annotated[Notes, Field(min_length=1)]
    scenarios: Notes = ()
    questions: Notes = ()
    applicability: Notes = ()
    perspectives: Annotated[tuple[Perspective, ...], Field(min_length=1, max_length=12)]
    steps: Annotated[tuple[Step, ...], Field(min_length=1, max_length=24)]
    inputs: Notes
    outputs: Notes
    limitations: Notes
    sources: Notes = ()
    references: Annotated[tuple[ReferenceUse, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def structure(self):
        perspectives = {item.id for item in self.perspectives}
        steps = {item.id: item.order for item in self.steps}
        reserved = {"method", "inputs", "outputs"}
        if (len(perspectives) != len(self.perspectives) or len(steps) != len(self.steps)
                or perspectives.intersection(steps) or reserved.intersection(perspectives | steps.keys())
                or len(set(steps.values())) != len(steps)
                or any(item.perspective not in perspectives or item.necessity == "CONDITIONAL" and not item.condition
                       or any(steps.get(parent, item.order) >= item.order for parent in item.prerequisites)
                       for item in self.steps)
                or any(use.position not in reserved | perspectives | steps.keys()
                       for use in self.references) or len(set(self.references)) != len(self.references)):
            raise ValueError("Invalid analysis path or reference position")
        return self


def fingerprint(definition, *, kind=None):
    def check(value):
        if isinstance(value, dict):
            for item in value.values():
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)
        else:
            B2Definition.plain_text(value)

    document = definition.model_dump(mode="json")
    if kind is not None:
        document = {"kind": kind, "definition": document}
    check(document)
    encoded = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    if len(encoded) > 96 * 1024:
        raise B32Error("INVALID_DEFINITION")
    return sha256(encoded).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    object_id: str
    revision: int
    digest: str
    definition: Definition
