"""Opt-in business inputs. No executable plans or provider credentials on the wire."""

from dataclasses import replace
from typing import Annotated, Literal

from pydantic import Field

from . import a4_consumer as v1
from .a4_consumer import Record, Token, _fields, _reference
from .a4_model import A4Error

REVISION = "a4.context-bundle.consumer.v2"


class BundleRequest(v1.BundleRequest):
    contract_revision: Literal["a4.context-bundle.consumer.v2"]
    references: Annotated[list[v1.ReferenceRequest | v1.ResourceReference], Field(min_length=1, max_length=8)]
    include_optional: bool = False

    def query(self):
        pins = tuple((r.asset_id, r.resource_revision, r.activation_revision)
                     for r in self.references if isinstance(r, v1.ResourceReference))
        if any(sum(ref.asset_id == key for ref in self.references) != 1 for key, *_ in pins):
            raise A4Error("INVALID_REQUEST")
        refs = [v1.ReferenceRequest(asset_id=r.asset_id) if isinstance(r, v1.ResourceReference) else r
                for r in self.references]
        base = v1.BundleRequest(references=refs, view=self.view, level=self.level, depth=self.depth,
                                include_related=self.include_related, budget=self.budget)
        return replace(base.query(), version=2, include_optional=self.include_optional, resource_pins=pins)


class Parameter(Record):
    name: Token
    datatype: Literal["string", "integer", "decimal", "boolean", "date", "dateTime"]
    unit: str | None = None
    scale: int | None = None


class Quantity(Record):
    operation: str
    operands: list[Token]
    scale: int
    missing: Literal["UNKNOWN"]


class Axis(Record):
    key: Token
    label: str | None
    datatype: str


class Window(Record):
    mode: Literal["FACTS", "RESULT"]
    grain: str
    date_role: str
    start: str
    end: str
    observed_at: str | None
    fixed_parameters: list[Parameter]
    period: Literal["FIXED", "WHOLE", "DAY", "MONTH"]
    dimensions: list[Axis]
    groups: list[list[Token]]
    filters: list[Token]
    operators: list[Literal["eq", "in"]]


class Metric(v1.Metric):
    parameters: list[Parameter]
    calculation: Quantity | None = None
    output: Literal["decimal", "integer"] | None = None
    scale: int | None = None
    window: Window | None = None
    input_status: Literal["DESCRIBED", "DEFINITION_ONLY"]


class Rule(v1.Rule):
    parameters: list[Parameter]
    policy: Literal["STRONG_KLEENE", "REQUIRE_COMPLETE"] | None = None
    constraint: Literal["HARD", "SOFT"] | None = None
    conclusions: list[Literal["SATISFIED", "UNSATISFIED", "UNKNOWN", "NOT_APPLICABLE"]] | None = None
    input_status: Literal["DESCRIBED", "DEFINITION_ONLY"]


class Term(v1.Term):
    target_kind: Literal["OBJECT", "PROPERTY", "METRIC"] | None = None


class Path(Record):
    iri: v1.IRI
    direction: Literal["OUTGOING", "INCOMING"]
    cardinality: Literal["SINGLE", "MULTIPLE", "UNKNOWN", "FORBIDDEN", "CONFLICT"]


class SemanticContent(v1.SemanticContent):
    paths: list[Path]


class ResultSource(Record):
    step_id: Token
    result_id: Token
    purpose: str
    row_bindings: dict[Token, Token] | None = None
    expected_outcome: Literal["SATISFIED", "UNSATISFIED"] | None = None


class Result(Record):
    result_id: Token
    name: str
    target: v1.FormalReference | None = None
    sources: list[ResultSource] | None = None
    datatype: str | None = None
    role: str | None = None
    unit: str | None = None
    grain: str | None = None


class Step(v1.Step):
    results: list[Result] | None = None


class Method(v1.Method):
    steps: list[Step]


class ModelContent(v1.ModelContent):
    content: SemanticContent | None = None


class TermContent(v1.TermContent):
    content: Term | None = None


class MetricContent(v1.MetricContent):
    content: Metric | None = None


class RuleContent(v1.RuleContent):
    content: Rule | None = None


class MethodContent(v1.MethodContent):
    content: Method | None = None


class Local(Record):
    kind: Literal["STEP", "PERSPECTIVE"]
    local_id: Token


class ProfessionalRelation(v1.ProfessionalRelation):
    mode: Literal["EXACT", "LATEST_COMPATIBLE"]
    condition_state: Literal["PENDING", "REQUIRED", "NOT_TRIGGERED"] | None = None
    target_local: Local | None = None
    input_bindings: list[dict[Token, Token]] | None = None


class Scope(Record):
    asset_id: v1.AssetId
    steps: list[Token]
    perspectives: list[Token]


Content = Annotated[ModelContent | TermContent | MetricContent | RuleContent | MethodContent |
                    v1.ExperienceContent | v1.JudgmentContent | v1.DecisionContent | v1.ActionContent |
                    v1.ResourceContent, Field(discriminator="asset_kind")]
Relation = Annotated[v1.OrdinaryRelation | ProfessionalRelation, Field(discriminator="kind")]
Limit = v1.Limit | Literal["CONDITION_PENDING", "RESTRICTED_CONTENT"]


class BundleResponse(v1.BundleResponse):
    contract_revision: Literal["a4.context-bundle.consumer.v2"]
    primary: Annotated[list[v1.Reference], Field(min_length=1, max_length=8)]
    contents: Annotated[list[Content], Field(max_length=24)]
    relations: Annotated[list[Relation], Field(max_length=64)]
    scope: list[Scope]
    dependency_coverage: Literal["COVERED", "INCOMPLETE", "PENDING", "NOT_CHECKED"]
    execution_readiness: Literal["UNKNOWN"]
    limits: list[Limit]
    warnings: list[Limit]


def method_results(steps, declarations, relations):
    """A reviewed binding is visible only through the corresponding authorized step and edge."""
    visible = {s["id"] for s in steps}

    def target(binding):
        ref = binding["target"]
        selector = dict(asset_id=binding["asset_id"], exact=dict(version=str(ref["revision"]),
                        digest=ref["digest"], activation_revision=binding["activation_revision"]))
        if binding["step_id"] in visible and any(
                edge.get("position") == binding["step_id"] and _reference(edge["target"]) == selector
                for edge in relations):
            return selector
        return None

    results = {}
    for uid in declarations.keys() & visible:
        values = results[uid] = []
        for item in declarations[uid]:
            value = _fields(item, ("result_id", "name"))
            values.append(value)
            if "output" in item:
                ref = target(item["output"])
                if ref and all(target(link) for link in item["sources"]):
                    value.update(_fields(item["output"]["shape"], ("role", "datatype", "unit", "grain")))
                    value.update(target=ref, sources=[_fields(s, ResultSource.model_fields) for s in item["sources"]])
    return results


def professional(kind, row):
    definition = row["definition"]
    if kind == "B1_MODEL":
        return dict(v1._professional(kind, row), paths=row["paths"])
    if kind == "B2_TERM":
        return dict(v1._professional(kind, row), target_kind=row.get("target_kind"))
    if kind == "B32_METHOD":
        body = v1._professional(kind, row)
        for step in body["steps"]:
            if step["id"] in row.get("results", {}):
                step["results"] = row["results"][step["id"]]
        return body
    if kind not in ("B2_METRIC", "B2_RULE"):
        return v1._professional(kind, row)

    expression = definition.get("expression") or {}
    reviewed = row.get("inputs")
    body = _fields(definition, v1.PROFESSIONAL[kind][1].model_fields)
    body["input_status"] = "DESCRIBED" if reviewed is not None else "DEFINITION_ONLY"
    if kind == "B2_RULE":
        rule = row.get("rule_contract")
        if rule:
            expression = rule["expression"]
            body.update(policy=expression["policy"], constraint=expression["constraint"],
                        conclusions=rule["outcomes"])
        body["parameters"] = expression.get("inputs", [])
        if reviewed is not None and reviewed["inputs"] != body["parameters"]:
            raise A4Error("UNAVAILABLE")
    else:
        program = definition.get("program") or {}
        body.update(parameters=program.get("inputs", expression.get("inputs", [])),
                    grain=definition["population"] if program else expression.get("grain", {}).get("iri"))
        if program:
            body.update(_fields(program, ("output", "scale")))
        if definition.get("calculation"):
            body["calculation"] = _fields(definition["calculation"], Quantity.model_fields)
        if reviewed is not None:
            body.update(_fields(reviewed, ("output", "scale", "window")))
    return body


def project(document):
    limits = document["limits"]
    relations = []
    for row in document["relations"]:
        edge = v1._relation(row)
        if row["kind"] == "PROFESSIONAL_REFERENCE":
            edge.update(_fields(row, ("mode", "condition_state", "input_bindings")))
            if "target_local" in row:
                edge["target_local"] = _fields(row["target_local"], Local.model_fields)
        relations.append(edge)
    result = dict(_fields(document, ("status", "view", "level", "observed_at", "depth", "scope", "completeness",
                                     "limits", "dependency_coverage", "execution_readiness")),
                  contract_revision=REVISION, primary=[_reference(r) for r in document["primary"]],
                  contents=[v1._content(item, professional) for item in document["contents"]],
                  relations=relations, followup=[_reference(r) for r in document["followup"]],
                  truncated=bool(set(limits) & {"BUDGET", "LOCAL_STRUCTURE", "METHOD_SCOPE", "RESTRICTED_CONTENT"}),
                  warnings=[limit for limit in limits if limit != "SUMMARY_ONLY"])
    v1._check_text(result)
    return BundleResponse.model_validate(result).model_dump(mode="json", exclude_unset=True)
