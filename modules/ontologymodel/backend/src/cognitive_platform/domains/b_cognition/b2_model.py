"""B2 professional definitions and bounded, declarative expression values."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from cognitive_platform.shared.errors import InternalCallError

from .b1_model import Model, Version


class B2Error(InternalCallError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


Kind = Literal["TERM", "METRIC", "RULE"]
Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")]
Name = Annotated[str, StringConstraints(min_length=1, max_length=160, strip_whitespace=True)]
Description = Annotated[str, StringConstraints(min_length=1, max_length=2000, strip_whitespace=True)]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
IRI = Annotated[str, StringConstraints(max_length=1024, pattern=r"^[A-Za-z][A-Za-z0-9+.-]*:[^\s<>]+$")]
Revision = Annotated[int, Field(ge=1, le=2**63 - 1)]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", revalidate_instances="always")


class Key(Record):
    kind: Kind
    object_id: Token

    def scope(self):
        return f"b2/{self.kind.lower()}/{self.object_id}"


class B2Reference(Key):
    source: Literal["B2"] = "B2"
    revision: Revision
    digest: Digest

    def key(self):
        return Key(kind=self.kind, object_id=self.object_id)


class B1Reference(Record):
    source: Literal["B1"] = "B1"
    domain: Token
    model: Token
    version: Token
    digest: Digest
    iri: IRI
    kind: Literal["CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY"]

    def key(self):
        return Version(Model(self.domain, self.model), self.version)


Reference = Annotated[B1Reference | B2Reference, Field(discriminator="source")]
Scalar = Literal["date", "string", "integer"]


class FieldReference(Record):
    source: Literal["FIELD"] = "FIELD"
    field: B1Reference
    datatype: Scalar


class Input(Record):
    name: Token
    datatype: Scalar


class Parameter(Record):
    source: Literal["INPUT"] = "INPUT"
    name: Token


class Value(Record):
    source: Literal["VALUE"] = "VALUE"
    value: str | int
    datatype: Scalar

    @field_validator("value")
    @classmethod
    def bounded(cls, value):
        if isinstance(value, str) and (len(value) > 160 or any(ord(char) < 32 for char in value)):
            raise ValueError("invalid literal")
        return value


Operand = Annotated[FieldReference | Parameter | Value, Field(discriminator="source")]


class Condition(Record):
    left: FieldReference
    operator: Literal["EQ", "LT", "LE", "GT", "GE"]
    right: Operand


class Expression(Record):
    schema_version: Literal[1] = 1
    inputs: Annotated[tuple[Input, ...], Field(max_length=16)] = ()
    joins: Annotated[tuple[B1Reference, ...], Field(max_length=8)] = ()
    filters: Annotated[tuple[Condition, ...], Field(max_length=16)] = ()


class LatestPerGrain(Record):
    version_order: FieldReference
    tie_break: FieldReference


class MetricExpression(Expression):
    grain: B1Reference
    select_latest: LatestPerGrain | None = None
    period: FieldReference | None = None
    group_by: Annotated[tuple[FieldReference, ...], Field(max_length=4)] = ()
    numerator: Condition
    aggregation: Literal["COUNT", "PERCENT_OF_ELIGIBLE"]
    nulls: Literal["EXCLUDE_UNKNOWN"] = "EXCLUDE_UNKNOWN"
    zero_denominator: Literal["NO_VALUE"] = "NO_VALUE"
    decimal_places: Annotated[int, Field(ge=0, le=6)] = 2


class RuleExpression(Expression):
    applies: Annotated[tuple[Condition, ...], Field(max_length=16)] = ()
    abnormal_when: Condition
    missing: Literal["UNDETERMINED"] = "UNDETERMINED"


_SECRET = re.compile(
    r"(?:password|passwd|pwd|secret|token|api[-_ ]?key|authorization)\s*[:=]"
    r"|[a-z][a-z0-9+.-]*://[^\s/@]+@[^\s/]+|-----BEGIN [^-]*PRIVATE KEY-----|\bBearer\s+\S+",
    re.IGNORECASE,
)


class Definition(Record):
    name: Name
    definition: Description
    domain: Token
    designation: Literal["DEMO", "TEST"] | None = None
    references: Annotated[tuple[Reference, ...], Field(max_length=24)] = ()

    @field_validator("*")
    @classmethod
    def plain_text(cls, value):
        for item in value if isinstance(value, tuple) else (value,):
            if isinstance(item, str) and (
                _SECRET.search(item) or any(ord(char) < 32 and char not in "\t\n" or 0xD800 <= ord(char) <= 0xDFFF
                                           for char in item)
            ):
                raise ValueError("invalid text")
        return value


class Term(Definition):
    kind: Literal["TERM"] = "TERM"
    aliases: Annotated[tuple[Name, ...], Field(max_length=32)] = ()


class Metric(Definition):
    kind: Literal["METRIC"] = "METRIC"
    population: Description
    time_basis: Description
    dimensions: Annotated[tuple[Name, ...], Field(max_length=16)] = ()
    conditions: Description
    unit: Name
    formula: Description
    expression: MetricExpression | None = None


class Rule(Definition):
    kind: Literal["RULE"] = "RULE"
    applicability: Description
    decision: Description
    outcomes: Description
    source_note: Description | None = None
    expression: RuleExpression | None = None


DEFINITIONS = {"TERM": Term, "METRIC": Metric, "RULE": Rule}


def fingerprint(definition):
    payload = json.dumps(definition.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    key: Key
    revision: int
    digest: str
    definition: Term | Metric | Rule

    @property
    def validation(self):
        return "STATIC_PASSED" if getattr(self.definition, "expression", None) is not None else "KNOWLEDGE_ONLY"

    @property
    def readiness(self):
        return "NOT_READY"


def literal_valid(value):
    if value.datatype == "integer":
        return type(value.value) is int
    if type(value.value) is not str:
        return False
    if value.datatype == "date":
        try:
            return date.fromisoformat(value.value).isoformat() == value.value
        except ValueError:
            return False
    return not _SECRET.search(value.value)
