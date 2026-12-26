"""B2 professional definitions and bounded, declarative expression values."""

from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
import json
import re
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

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


class TermOrigin(Record):
    kind: Literal["OBJECT", "PROPERTY", "METRIC"]
    metric_asset_id: Token | None = None
    draft_key: Digest
    draft_revision: Revision


class Term(Definition):
    definition: Annotated[str, StringConstraints(max_length=2000, strip_whitespace=True)] = ""
    # Keep legacy payloads and their approved digests byte-for-byte compatible.
    origin: TermOrigin | None = Field(default=None, exclude_if=lambda value: value is None)
    kind: Literal["TERM"] = "TERM"
    aliases: Annotated[tuple[Name, ...], Field(max_length=32)] = ()


class QuantityCalculation(Record):
    """Ordered, bounded decimal requirements for a consumer. No executable formula text."""

    schema_version: Literal[2] = 2
    operation: Literal["SUM_DIFFERENCE_PLUS_SUM", "POSITIVE_DIFFERENCE", "CONVERT_NET", "SUM_PATH_PRODUCTS"]
    operands: Annotated[tuple[Token, ...], Field(min_length=2, max_length=4)]
    scale: Annotated[int, Field(ge=0, le=12)]
    missing: Literal["UNKNOWN"] = "UNKNOWN"

    @model_validator(mode="after")
    def validate_slots(self):
        # Ordered roles: (+,-,+) independent sums, (a-b)+, net × factor,
        # sum of root quantity × path products of usage × (1 + loss fraction).
        arity = {"SUM_DIFFERENCE_PLUS_SUM": 3, "POSITIVE_DIFFERENCE": 2,
                 "CONVERT_NET": 2, "SUM_PATH_PRODUCTS": 3}
        if len(self.operands) != arity[self.operation] or len(set(self.operands)) != len(self.operands):
            raise ValueError("Wrong or duplicated quantity operands")
        return self


class ProgramInput(Record):
    name: Token
    datatype: Literal["date", "dateTime", "integer", "decimal", "boolean", "string"]


class MetricProgram(Record):
    """V3 stores the canonical typed source, never executable text."""
    schema_version: Literal[3] = 3
    source_json: Annotated[str, Field(max_length=131072)]
    output: Literal["integer", "decimal"]
    scale: Annotated[int, Field(ge=0, le=12)] | None
    inputs: Annotated[tuple[ProgramInput, ...], Field(max_length=16)]


class Metric(Definition):
    kind: Literal["METRIC"] = "METRIC"
    population: Description
    time_basis: Description
    dimensions: Annotated[tuple[Name, ...], Field(max_length=16)] = ()
    conditions: Description
    unit: Name
    formula: Description
    expression: MetricExpression | None = None
    calculation: QuantityCalculation | None = Field(default=None, exclude_if=lambda value: value is None)
    program: MetricProgram | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def one_calculation(self):
        if sum(v is not None for v in (self.program, self.calculation, self.expression)) > 1:
            raise ValueError("Ambiguous metric calculation")
        return self


class RuleType(Record):
    datatype: Literal["date", "string", "integer", "decimal", "boolean"]
    unit: Name | None = None
    scale: Annotated[int, Field(ge=0, le=12)] | None = None

    @model_validator(mode="after")
    def numeric_type(self):
        if (self.datatype == "decimal") != (self.scale is not None):
            raise ValueError("decimal requires an explicit scale")
        if self.unit is not None and (self.datatype not in ("integer", "decimal") or _SECRET.search(self.unit)):
            raise ValueError("invalid unit")
        return self

    def signature(self):
        return self.datatype, self.unit, self.scale


class RuleInput(RuleType):
    name: Token


class RuleLiteral(RuleType):
    source: Literal["VALUE"] = "VALUE"
    value: str | int | bool

    @model_validator(mode="after")
    def typed_value(self):
        if self.datatype == "decimal":
            suffix = rf"\.[0-9]{{{self.scale}}}" if self.scale else ""
            if type(self.value) is not str or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,25})" + suffix, self.value):
                raise ValueError("expected fixed-point decimal string")
        elif self.datatype == "boolean":
            if type(self.value) is not bool:
                raise ValueError("expected boolean")
        elif not literal_valid(Value(value=self.value, datatype=self.datatype)):
            raise ValueError("invalid typed literal")
        return self


class RuleFact(RuleInput):
    """Named requirement on an external evidence provider, never a caller argument."""

    source: Literal["FACT"] = "FACT"
    scope_inputs: Annotated[tuple[Token, ...], Field(max_length=16)] = ()


class RuleAttribute(RuleType):
    source: Literal["FIELD"] = "FIELD"
    field: B1Reference


Bindings = Annotated[tuple[tuple[Token, Token], ...], Field(max_length=16)]  # target input -> local input


class RuleMetric(RuleType):
    source: Literal["METRIC"] = "METRIC"
    reference: B2Reference
    bindings: Bindings = ()
    scope_inputs: Annotated[tuple[Token, ...], Field(max_length=16)] = ()


RuleOperand = Annotated[RuleFact | RuleAttribute | RuleMetric | Parameter | RuleLiteral, Field(discriminator="source")]


class Comparison(Record):
    op: Literal["COMPARE"] = "COMPARE"
    name: Token
    left: RuleOperand
    operator: Literal["EQ", "LT", "LE", "GT", "GE"]
    right: RuleOperand


class RelationExists(Record):
    op: Literal["EXISTS"] = "EXISTS"
    name: Token
    relation: B1Reference
    target: B1Reference
    target_key: Token


class RuleUse(Record):
    op: Literal["RULE"] = "RULE"
    name: Token
    reference: B2Reference
    subject_key: Token
    bindings: Bindings = ()


class Logic(Record):
    op: Literal["AND", "OR", "NOT"]
    name: Token
    children: Annotated[tuple[Token, ...], Field(min_length=1, max_length=16)]


# Each ordered group consumes previously declared names. The last node is its sole root.
RuleNode = Annotated[Comparison | RelationExists | RuleUse | Logic, Field(discriminator="op")]
Clause = Annotated[tuple[RuleNode, ...], Field(min_length=1, max_length=48)]


class EvidenceRule(Record):
    schema_version: Literal[2]
    subject: B1Reference
    constraint: Literal["HARD", "SOFT"]
    policy: Literal["STRONG_KLEENE", "REQUIRE_COMPLETE"] = "STRONG_KLEENE"
    inputs: Annotated[tuple[RuleInput, ...], Field(max_length=16)] = ()
    applies: Clause | None = None
    decision: Clause


class Rule(Definition):
    kind: Literal["RULE"] = "RULE"
    applicability: Description
    decision: Description
    outcomes: Description
    source_note: Description | None = None
    expression: RuleExpression | EvidenceRule | None = None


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
        if getattr(self.definition, "calculation", None) is not None or getattr(self.definition, "program", None):
            return "STATIC_PASSED"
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


# 内部规划值对象，与 v1 Definition、Snapshot 和持久化摘要分离。
class MetricArgument(Value):
    name: Token


class MetricSlice(Record):
    date_role: Token
    grain: Token
    unit: Name
    start: date
    end: date
    arguments: Annotated[tuple[MetricArgument, ...], Field(max_length=16)] = ()
    observed_at: AwareDatetime | None = None


class MetricSlicePolicy(Record):
    """精确指标版本经专业确认的切片约束，由受信装配读取。"""

    date_role: Token
    grain: Token
    unit: Name
    start: date
    end: date
    inputs: Annotated[tuple[Input, ...], Field(max_length=16)] = ()
    period_field: B1Reference | None = None
    requires_observation: bool = False


class MetricSourceSelection(Record):
    mode: Literal["RESULT", "FACTS"]
    binding_id: Token


class MetricResourceRef(Record):
    """A5/C1 的逻辑引用，物理 Mapping 及访问配置仍由拥有方解析。"""

    source_id: Token
    source_revision: Revision
    resource_id: Token
    resource_revision: Revision
    mapping_id: Token
    mapping_revision: Revision


class MetricResultSource(Record):
    """结果粒度和参数必须与请求严格一致，贡献范围证明由 C2/G 提供。"""

    resource: MetricResourceRef
    result_slice: MetricSlice
    contribution_proof_ref: Token | None = None


class MetricFactSet(Record):
    name: Token
    resource: MetricResourceRef
    grain: Token
    keys: Annotated[tuple[Token, ...], Field(min_length=1, max_length=8)]
    dimensions: Annotated[tuple[Token, ...], Field(max_length=16)] = ()
    unit: Name
    time_role: Token


class MetricFactsSource(Record):
    """各集合按自己的业务键完整读取，实际聚合和组合由执行方完成。"""

    collections: Annotated[tuple[MetricFactSet, ...], Field(min_length=1, max_length=8)]
    completeness: Literal["REQUIRED"] = "REQUIRED"

    @property
    def requires_common_observation(self):
        return len(self.collections) > 1


class ReviewedMetricSource(Record):
    """受信读取返回的生效指标和审核绑定证据。请求方只能指定选择标识。"""

    reference: B2Reference
    selection: MetricSourceSelection
    policy: MetricSlicePolicy
    review_ref: Token
    valid_from: AwareDatetime
    valid_until: AwareDatetime
    source: MetricResultSource | MetricFactsSource


@dataclass(frozen=True)
class MetricAcquisition:
    """已经校验的内部读取需求，执行点仍须重新核对权限、版本和证据。"""

    snapshot: Snapshot
    selection: MetricSourceSelection
    requested_slice: MetricSlice
    source: MetricResultSource | MetricFactsSource
    review_ref: str
    valid_until: datetime
    dependencies: tuple[B2Reference, ...] = ()


class EffectiveMetric(Record):
    """Projection of an A1/A6 version checked against the B2 professional approval."""

    reference: B2Reference
    asset_id: Token
    lifecycle_revision: Revision
    review_revision: Revision
    review_ref: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{1,128}$")]


class MetricSourceBinding(Record):
    """Single source selected by the owner. The separate approval covers this entire snapshot."""

    metric: EffectiveMetric
    reviewed: ReviewedMetricSource
    generations: Annotated[tuple[tuple[Token, Revision], ...], Field(min_length=1, max_length=8)]


class MetricCoverage(Record):
    """Current owner attestations for the requested slice, not query pages or a seed manifest."""

    binding_digest: Digest
    releases: Annotated[tuple[tuple[MetricResourceRef, Revision], ...], Field(min_length=1, max_length=8)]
    requested: MetricSlice
    user: Name
    client: Name
    client_kind: Literal["application", "agent"]
    valid_until: AwareDatetime
    contributions: Token | None = None
    collections: Annotated[tuple[tuple[Token, Token], ...], Field(max_length=8)] = ()
    observation: Token | None = None
