"""Wire contract and allow-listed projection for the A4 consumer facade."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .a123_model import text
from .a4_model import A4Error, ConsumerContextQuery, ContextBudget, ContextLevel, ContextReference, ExactReference

REVISION = "a4.context-bundle.consumer.v1"
REQUEST_BYTES = 32_768
AssetId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Token = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")]
Revision = Annotated[int, Field(ge=1, lt=2**64)]
IRI = Annotated[str, StringConstraints(max_length=1024, pattern=r"^[A-Za-z][A-Za-z0-9+.-]*:[^\s<>]+$")]
UnitKind = Literal["CLASS", "DATATYPE_PROPERTY", "OBJECT_PROPERTY"]
Level = Literal["SUMMARY", "STANDARD"]
Role = Literal["PRIMARY", "PROFESSIONAL_DEPENDENCY", "AUXILIARY_RELATED"]
Limit = Literal["SUMMARY_ONLY", "DEPENDENCY_DEPTH", "CONDITIONAL_SCOPE", "METHOD_SCOPE",
                "LOCAL_STRUCTURE", "RELATED_WINDOW", "BUDGET"]
ResourceKind = Literal["RELATIONAL", "GRAPH", "DOCUMENT"]
Necessity = Literal["REQUIRED", "OPTIONAL", "CONDITIONAL"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Exact(Record):
    model_config = ConfigDict(json_schema_extra={"anyOf": [
        {"required": ["iri", "semantic_kind"],
         "properties": {"iri": {"type": "string"}, "semantic_kind": {"type": "string"}}},
        {"properties": {name: {"type": "null"} for name in ("iri", "semantic_kind", "annotation_revision")}},
    ]})
    version: Token
    digest: Digest
    activation_revision: Revision
    iri: IRI | None = None
    semantic_kind: UnitKind | None = None
    annotation_revision: Revision | None = None

    def selector(self):
        return ExactReference(**self.model_dump())

    @model_validator(mode="after")
    def validate_selector(self):
        try:
            self.selector()
        except A4Error:
            raise ValueError("Invalid Exact reference") from None
        return self


class ReferenceRequest(Record):
    asset_id: AssetId
    exact: Exact | None = None
    steps: Annotated[list[Token], Field(max_length=12)] = Field(default_factory=list)
    perspectives: Annotated[list[Token], Field(max_length=12)] = Field(default_factory=list)


class Budget(Record):
    units: Annotated[int, Field(ge=1, le=24)] = 24
    relations: Annotated[int, Field(ge=1, le=64)] = 64
    response_bytes: Annotated[int, Field(ge=1, le=196_608)] = 196_608
    seconds: Annotated[int, Field(ge=1, le=15)] = 15


class BundleRequest(Record):
    references: Annotated[list[ReferenceRequest], Field(min_length=1, max_length=8)]
    view: Literal["CONSUMER"] = "CONSUMER"
    level: Level = "STANDARD"
    depth: Annotated[int, Field(ge=0, le=2)] = 1
    include_related: bool = False
    budget: Budget = Field(default_factory=Budget)

    def query(self):
        if self.level == "SUMMARY" and any(ref.steps or ref.perspectives for ref in self.references):
            raise A4Error("INVALID_REQUEST")
        return ConsumerContextQuery(
            tuple(ContextReference(ref.asset_id, ref.exact.selector() if ref.exact else None,
                                   tuple(ref.steps), tuple(ref.perspectives)) for ref in self.references),
            level=ContextLevel(self.level), depth=self.depth, include_related=self.include_related,
            budget=ContextBudget(**self.budget.model_dump()),
        )


class FormalReference(Record):
    asset_id: AssetId
    exact: Exact


class ResourceReference(Record):
    asset_id: AssetId
    resource_revision: Revision
    activation_revision: Revision


Reference = FormalReference | ResourceReference


class SemanticUnit(Record):
    iri: IRI
    kinds: list[str]
    domains: list[IRI]
    ranges: list[IRI]
    superclasses: list[IRI]


class SemanticNeighbor(Record):
    kind: Literal["PACKAGE_MEMBER", "domains", "ranges", "superclasses"]
    direction: Literal["OUTGOING", "INCOMING"]
    unit: SemanticUnit


class Section(Record):
    kind: Literal["NAME", "DESCRIPTION", "ALIAS"]
    text: str
    language: str | None
    source: Literal["B1/model.label", "B1/TTL.labels", "B1/TTL.comments",
                    "B1/annotation.name", "B1/annotation.aliases", "B1/annotation.description"]


class SemanticContent(Record):
    sections: list[Section]
    unit: SemanticUnit | None
    local_structure: Annotated[list[SemanticNeighbor], Field(max_length=8)]
    local_structure_limited: bool


class Term(Record):
    name: str
    definition: str
    domain: Token
    aliases: list[str]


class Parameter(Record):
    name: Token
    datatype: Literal["date", "string", "integer"]


class Metric(Record):
    name: str
    definition: str
    domain: Token
    population: str
    time_basis: str
    dimensions: list[str]
    conditions: str
    unit: str
    formula: str
    grain: IRI | None
    parameters: list[Parameter]


class Rule(Record):
    name: str
    definition: str
    domain: Token
    applicability: str
    decision: str
    outcomes: str
    source_note: str | None
    parameters: list[Parameter]


class Knowledge(Record):
    name: str
    domain: Token
    summary: str
    aliases: list[str]
    definition: str | None = None
    limitations: list[str] | None = None
    sources: list[str] | None = None


class Experience(Knowledge):
    background: list[str] | None = None
    insights: list[str] | None = None
    applicability: list[str] | None = None


class Perspective(Record):
    id: Token
    name: str
    description: str
    focus: list[str]
    condition: str | None


class Step(Record):
    id: Token
    perspective: Token
    order: int
    objective: str
    method: str
    description: str
    necessity: Necessity
    condition: str | None
    prerequisites: list[Token]
    inputs: list[str]
    outputs: list[str]


class Method(Knowledge):
    objectives: list[str] | None = None
    scenarios: list[str] | None = None
    questions: list[str] | None = None
    applicability: list[str] | None = None
    inputs: list[str] | None = None
    outputs: list[str] | None = None
    perspectives: list[Perspective]
    steps: list[Step]


class Judgment(Knowledge):
    questions: list[str] | None = None
    scenarios: list[str] | None = None
    evidence_basis: list[str] | None = None
    reasoning: list[str] | None = None
    conclusions: list[str] | None = None


class Decision(Knowledge):
    questions: list[str] | None = None
    scenarios: list[str] | None = None
    factors: list[str] | None = None
    evaluation: list[str] | None = None
    principles: list[str] | None = None


class Action(Knowledge):
    situations: list[str] | None = None
    objectives: list[str] | None = None
    recommendations: list[str] | None = None
    constraints: list[str] | None = None
    implementation: list[str] | None = None
    risks: list[str] | None = None


class Content(Record):
    reference: FormalReference
    roles: list[Role]
    label: str
    description: str | None = None
    untrusted: Literal[True]


class ModelContent(Content):
    asset_kind: Literal["B1_MODEL"]
    source: Literal["B1/TTL"]
    content: SemanticContent | None = None


class TermContent(Content):
    asset_kind: Literal["B2_TERM"]
    source: Literal["B2.1/definition"]
    content: Term | None = None


class MetricContent(Content):
    asset_kind: Literal["B2_METRIC"]
    source: Literal["B2.2/definition"]
    content: Metric | None = None


class RuleContent(Content):
    asset_kind: Literal["B2_RULE"]
    source: Literal["B2.3/definition"]
    content: Rule | None = None


class ExperienceContent(Content):
    asset_kind: Literal["B31_EXPERIENCE"]
    source: Literal["B3.1/definition"]
    content: Experience | None = None


class MethodContent(Content):
    asset_kind: Literal["B32_METHOD"]
    source: Literal["B3.2/definition"]
    content: Method | None = None


class JudgmentContent(Content):
    asset_kind: Literal["B33_JUDGMENT"]
    source: Literal["B3.3/definition"]
    content: Judgment | None = None


class DecisionContent(Content):
    asset_kind: Literal["B34_DECISION"]
    source: Literal["B3.4/definition"]
    content: Decision | None = None


class ActionContent(Content):
    asset_kind: Literal["B35_ACTION"]
    source: Literal["B3.5/definition"]
    content: Action | None = None


class ResourceContent(Record):
    reference: ResourceReference
    roles: list[Role]
    label: str
    untrusted: Literal[True]
    asset_kind: Literal["C1_RESOURCE"]
    source: Literal["C1/registry"]
    resource_kind: ResourceKind
    supply_mode: Literal["HELD", "REFERENCED"]


ContentItem = Annotated[
    ModelContent | TermContent | MetricContent | RuleContent | ExperienceContent | MethodContent |
    JudgmentContent | DecisionContent | ActionContent | ResourceContent, Field(discriminator="asset_kind"),
]


class Relation(Record):
    source: Reference
    target: Reference
    included: bool


class OrdinaryRelation(Relation):
    kind: Literal["RELATED_TO", "SOURCE", "DEPENDS_ON"]
    role: Literal["AUXILIARY_RELATED"]
    authority: Literal["A5/ordinary"]


class ProfessionalRelation(Relation):
    kind: Literal["PROFESSIONAL_REFERENCE"]
    role: Literal["PROFESSIONAL_DEPENDENCY"]
    authority: Literal["B2/definition", "B3.1/definition", "B3.2/definition",
                       "B3.3/definition", "B3.4/definition", "B3.5/definition"]
    position: Token
    purpose: str
    necessity: Necessity
    selection: Literal["REFERENCE_ONLY"] | None = None
    condition: str | None = None
    untrusted: Literal[True]


RelationItem = Annotated[OrdinaryRelation | ProfessionalRelation, Field(discriminator="kind")]


class BundleResponse(Record):
    contract_revision: Literal["a4.context-bundle.consumer.v1"]
    status: Literal["OK"]
    view: Literal["CONSUMER"]
    level: Level
    observed_at: Annotated[str, Field(json_schema_extra={"format": "date-time"})]
    depth: Annotated[int, Field(ge=0, le=2)]
    primary: Annotated[list[FormalReference], Field(min_length=1, max_length=8)]
    contents: Annotated[list[ContentItem], Field(max_length=24)]
    relations: Annotated[list[RelationItem], Field(max_length=64)]
    followup: list[Reference]
    completeness: Literal["COMPLETE", "LIMITED"]
    limits: list[Limit]
    truncated: bool
    warnings: list[Limit]


class ErrorDetail(Record):
    code: Literal["INVALID_REQUEST", "AUTHENTICATION_REQUIRED", "ASSET_UNAVAILABLE", "REQUEST_LIMIT",
                  "RESPONSE_LIMIT", "UNAVAILABLE"]


class BundleError(Record):
    error: ErrorDetail


PROFESSIONAL = {
    "B1_MODEL": ("B1/TTL", SemanticContent),
    "B2_TERM": ("B2.1/definition", Term),
    "B2_METRIC": ("B2.2/definition", Metric),
    "B2_RULE": ("B2.3/definition", Rule),
    "B31_EXPERIENCE": ("B3.1/definition", Experience),
    "B32_METHOD": ("B3.2/definition", Method),
    "B33_JUDGMENT": ("B3.3/definition", Judgment),
    "B34_DECISION": ("B3.4/definition", Decision),
    "B35_ACTION": ("B3.5/definition", Action),
}


def _fields(row, names):
    return {name: row[name] for name in names if name in row}


def _reference(row):
    if "resource_revision" in row:
        return _fields(row, ResourceReference.model_fields)
    return {"asset_id": row["asset_id"], "exact": {
        name: value for name, value in _fields(row["exact_reference"], Exact.model_fields).items() if value is not None
    }}


def _unit(row):
    return {name: list(row[name]) if name != "iri" else row[name] for name in SemanticUnit.model_fields}


def _professional(kind, row):
    definition = row["definition"]
    if kind == "B1_MODEL":
        return {
            "sections": [_fields(s, Section.model_fields) for s in definition["sections"]],
            "unit": _unit(definition["unit"]) if definition["unit"] else None,
            "local_structure": [{"kind": n["kind"], "direction": n["direction"], "unit": _unit(n["unit"])}
                                for n in row["local_structure"]],
            "local_structure_limited": row["local_structure_limited"],
        }
    _, body_type = PROFESSIONAL[kind]
    body = _fields(definition, body_type.model_fields)
    if kind in ("B2_METRIC", "B2_RULE"):
        if definition.get("calculation"):
            raise A4Error("UNAVAILABLE")
        expression = definition["expression"]
        if definition.get("program"):
            inputs = definition["program"]["inputs"]
            if any(p["datatype"] not in ("integer", "string", "date") for p in inputs):
                raise A4Error("UNAVAILABLE")
            return dict(body, parameters=[_fields(p, Parameter.model_fields) for p in inputs],
                        grain=definition["population"])
        if expression and (expression.get("schema_version") == 2 or any(
                p["datatype"] not in ("integer", "string", "date") for p in expression["inputs"])):
            # v1 cannot express policy, fixed-point scale, units or four-state outcomes.
            raise A4Error("UNAVAILABLE")
        body["parameters"] = [_fields(p, Parameter.model_fields) for p in expression["inputs"]] if expression else []
        if kind == "B2_METRIC":
            body["grain"] = expression["grain"]["iri"] if expression else None
    return body


def _content(row, professional=_professional):
    common = {"reference": _reference(row["reference"]), "roles": row["roles"], "untrusted": True}
    if "asset" not in row:
        data = row["professional"]
        return dict(common, asset_kind="C1_RESOURCE", source="C1/registry", label=data["title"],
                    resource_kind=data["kind"], supply_mode=data["supply_mode"])
    asset = row["asset"]
    kind = asset["kind"]
    source, _ = PROFESSIONAL[kind]
    result = dict(common, asset_kind=kind, source=source, label=asset["name"], description=asset["description"])
    if "professional" in row:
        result["content"] = professional(kind, row["professional"])
    return result


def _relation(row):
    result = _fields(row, ("kind", "role", "authority", "included"))
    result.update(source=_reference(row["source"]), target=_reference(row["target"]))
    if row["kind"] == "PROFESSIONAL_REFERENCE":
        result.update(_fields(row, ("position", "purpose", "necessity", "selection", "condition")), untrusted=True)
    return result


def _check_text(value):
    # Professional prose is data. Apply the existing A-domain credential/control-character guard
    # to strings before they cross the consumer boundary without changing their wording.
    if isinstance(value, str):
        text(value, len(value), optional=True)
    elif isinstance(value, dict):
        for child in value.values():
            _check_text(child)
    elif isinstance(value, list):
        for child in value:
            _check_text(child)


def project(document):
    limits = document["limits"]
    response = dict(
        _fields(document, ("status", "view", "level", "observed_at", "depth", "completeness", "limits")),
        contract_revision=REVISION, primary=[_reference(ref) for ref in document["primary"]],
        contents=[_content(item) for item in document["contents"]], relations=[_relation(row) for row in document["relations"]],
        followup=[_reference(ref) for ref in document["followup"]],
        truncated=any(limit in limits for limit in ("BUDGET", "LOCAL_STRUCTURE", "METHOD_SCOPE")),
        warnings=[limit for limit in limits if limit != "SUMMARY_ONLY"],
    )
    _check_text(response)
    return BundleResponse.model_validate(response).model_dump(mode="json", exclude_unset=True)
