"""Distinguish the five professional definitions while keeping the BE-13 method shape."""

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .b2_model import Description, Name, Record, Token
from .b32_model import B3Kind, B32Error, Definition, Notes, ReferenceUse, Snapshot, fingerprint as method_fingerprint


B3Error = B32Error
CoreNotes = Annotated[Notes, Field(min_length=1)]
IDENTIFICATION = frozenset(("name", "domain", "summary", "aliases", "designation"))


class Knowledge(Record):
    name: Name
    domain: Token
    definition: Description
    summary: Description
    designation: Literal["DEMO", "TEST"] | None = None
    aliases: Annotated[tuple[Name, ...], Field(max_length=12)] = ()
    limitations: CoreNotes
    sources: CoreNotes
    references: Annotated[tuple[ReferenceUse, ...], Field(max_length=32)] = ()

    @classmethod
    def content_fields(cls):
        return cls.model_fields.keys() - IDENTIFICATION - {"references"}

    @model_validator(mode="after")
    def reference_positions(self):
        positions = self.content_fields() | {"asset"}
        if (any(use.position not in positions or use.necessity == "CONDITIONAL" and use.condition is None
                for use in self.references) or len(set(self.references)) != len(self.references)):
            raise ValueError("Invalid reference position or applicability condition")
        return self


class Experience(Knowledge):
    background: CoreNotes
    insights: CoreNotes
    applicability: CoreNotes


class Judgment(Knowledge):
    questions: CoreNotes
    scenarios: CoreNotes
    evidence_basis: CoreNotes
    reasoning: CoreNotes
    conclusions: CoreNotes


class Decision(Knowledge):
    questions: CoreNotes
    scenarios: CoreNotes
    factors: CoreNotes
    evaluation: CoreNotes
    principles: CoreNotes


class Action(Knowledge):
    situations: CoreNotes
    objectives: CoreNotes
    recommendations: CoreNotes
    constraints: CoreNotes
    implementation: CoreNotes
    risks: CoreNotes


DEFINITIONS = {
    "B3.1": Experience, "B3.2": Definition, "B3.3": Judgment, "B3.4": Decision, "B3.5": Action,
}


@dataclass(frozen=True)
class ClassifiedSnapshot(Snapshot):
    definition: Knowledge
    kind: B3Kind


def fingerprint(kind, definition):
    return method_fingerprint(definition, kind=None if kind == "B3.2" else kind)


def snapshot(kind, object_id, revision, digest, definition):
    values = (object_id, revision, digest, definition)
    return Snapshot(*values) if kind == "B3.2" else ClassifiedSnapshot(*values, kind)
