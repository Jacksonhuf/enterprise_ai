"""B2 v2 professional checks and outcome contract. No fact access or predicate execution."""

from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field

from cognitive_platform.shared.errors import AuthorizationDenied

from .b2_model import (
    B1Reference, B2Error, B2Reference, Comparison, EvidenceRule, Logic, Parameter, Record, RelationExists,
    RuleAttribute, RuleFact, RuleLiteral, RuleMetric, RuleUse, Token, fingerprint,
)


def program_bindings(metric, bindings, inputs):
    """D additionally checks axis types and permission against the exact reviewed source."""
    expected = {p.name: (p.datatype, None, None) for p in metric.program.inputs}
    for key, local in bindings.items():
        spec = inputs.get(local)
        if spec and spec[1] is None and (key in metric.dimensions or
                                        key in expected and spec[0] == expected[key][0] == "decimal"):
            expected[key] = spec
    return expected


def references(expression):
    yield expression.subject
    for node in (*(expression.applies or ()), *expression.decision):
        if isinstance(node, Comparison):
            for operand in (node.left, node.right):
                if isinstance(operand, RuleAttribute):
                    yield operand.field
                if isinstance(operand, RuleMetric):
                    yield operand.reference
        elif isinstance(node, RelationExists):
            yield node.relation
            yield node.target
        elif isinstance(node, RuleUse):
            yield node.reference


def _require(condition, code="INVALID_EXPRESSION"):
    if not condition:
        raise B2Error(code)


def _validate(expression, semantic, targets):
    subject = expression.subject
    _require(subject.kind == "CLASS", "INVALID_REFERENCE")
    for ref in references(expression):
        if type(ref) is B1Reference:
            _require((ref.key(), ref.digest) == (subject.key(), subject.digest), "INVALID_REFERENCE")
    inputs = {i.name: i.signature() for i in expression.inputs}
    _require(len(inputs) == len(expression.inputs))
    facts = {}

    def arguments(bindings, expected):
        supplied = dict(bindings)
        _require(len(supplied) == len(bindings) and supplied.keys() == expected.keys()
                 and all(inputs.get(v) == expected[k] for k, v in supplied.items()), "INVALID_BINDING")

    def operand(item):
        if type(item) is Parameter:
            _require(item.name in inputs, "INVALID_BINDING")
            return inputs[item.name]
        if type(item) in (RuleFact, RuleMetric):
            _require(len(set(item.scope_inputs)) == len(item.scope_inputs) and set(item.scope_inputs) <= inputs.keys(),
                     "INVALID_BINDING")
        if type(item) is RuleFact:
            _require(item.name not in inputs and facts.setdefault(item.name, item) == item)
        elif type(item) is RuleAttribute:
            unit = semantic(item.field)
            _require(item.field.kind == "DATATYPE_PROPERTY" and subject.iri in unit.domains
                     and unit.ranges == ("http://www.w3.org/2001/XMLSchema#" + item.datatype,), "INVALID_FIELD_TYPE")
        elif type(item) is RuleMetric:
            _require(item.reference.kind == "METRIC", "INVALID_REFERENCE")
            target = targets[item.reference]
            _require(target.unit == item.unit and item.datatype in ("integer", "decimal"), "INVALID_FIELD_TYPE")
            if target.calculation:
                _require((item.datatype, item.scale) == ("decimal", target.calculation.scale), "INVALID_FIELD_TYPE")
            declared = target.expression
            if declared is not None:
                _require((item.datatype, item.scale) == (("integer", None) if declared.aggregation == "COUNT"
                                                        else ("decimal", declared.decimal_places)), "INVALID_FIELD_TYPE")
            if target.program:
                declared = target.program
                _require((item.datatype, item.scale) == (declared.output, declared.scale), "INVALID_FIELD_TYPE")
            expected = {p.name: (p.datatype, None, None) for p in declared.inputs} if declared else {}
            if target.program:
                expected = program_bindings(target, dict(item.bindings), inputs)
            arguments(item.bindings, expected)
        return item.signature()

    seen = set()
    for clause in (expression.applies, expression.decision):
        if clause is None:
            continue
        roots = {}
        for node in clause:
            _require(node.name not in seen)
            seen.add(node.name)
            depth = 1
            if type(node) is Logic:
                _require(len(node.children) == 1 if node.op == "NOT" else len(node.children) >= 2)
                _require(len(set(node.children)) == len(node.children) and set(node.children) <= roots.keys())
                depth += max(roots.pop(k) for k in node.children)
                _require(depth <= 8, "RULE_BUDGET")
            elif type(node) is RelationExists:
                unit = semantic(node.relation)
                _require(node.relation.kind == "OBJECT_PROPERTY" and node.target.kind == "CLASS"
                         and unit.domains == (subject.iri,) and unit.ranges == (node.target.iri,)
                         and inputs.get(node.target_key) == ("string", None, None), "INVALID_RELATION")
            elif type(node) is RuleUse:
                _require(node.reference.kind == "RULE" and inputs.get(node.subject_key) == ("string", None, None),
                         "INVALID_REFERENCE")
                child = targets[node.reference].expression
                _require(type(child) is EvidenceRule, "REFERENCE_UNAVAILABLE")
                _require(expression.constraint != "HARD" or child.constraint == "HARD", "INVALID_REFERENCE")
                arguments(node.bindings, {p.name: p.signature() for p in child.inputs})
            else:
                left, right = operand(node.left), operand(node.right)
                _require(left == right and not isinstance(node.left, RuleLiteral)
                         and (node.operator == "EQ" or left[0] not in ("string", "boolean")), "INVALID_OPERAND")
            roots[node.name] = depth
        _require(len(roots) == 1)


def validate_rule(rule, semantic, read):
    """Expand exact paths (including repeated uses), with bounded work and no ID-only cycle test."""
    remaining = 64
    visited = {}
    digests = {}

    def visit(definition, active):
        nonlocal remaining
        expr = definition.expression
        refs = list(definition.references)
        if type(expr) is EvidenceRule:
            refs.extend(references(expr))
        targets = {}
        for ref in refs:
            if type(ref) is B1Reference:
                semantic(ref)
                continue
            _require(ref not in active, "INVALID_REFERENCE")
            _require(len(active) < 8 and remaining > 0, "RULE_BUDGET")
            remaining -= 1
            _require(digests.setdefault((ref.key(), ref.revision), ref.digest) == ref.digest, "INVALID_REFERENCE")
            if ref not in visited:
                row = read(ref)
                _require(row.key == ref.key() and row.revision == ref.revision and row.digest == ref.digest
                         and row.definition.kind == ref.kind and fingerprint(row.definition) == ref.digest,
                         "REFERENCE_UNAVAILABLE")
                visited[ref] = row.definition
            target = targets[ref] = visited[ref]
            if ref.kind in ("RULE", "METRIC"):
                visit(target, active | {ref})
        if type(expr) is EvidenceRule:
            _validate(expr, semantic, targets)

    visit(rule, set())
    return tuple(visited)


@dataclass(frozen=True)
class RuleContract:
    """Static requirements only. This object grants neither activation nor access to facts."""

    reference: B2Reference
    expression: EvidenceRule
    dependencies: tuple[B2Reference, ...]

    def bind(self, parameters):
        """Require the declared units, scale and types. No implicit conversions or policy overrides."""
        expected = {item.name: item.signature() for item in self.expression.inputs}
        _require(type(parameters) is dict and parameters.keys() == expected.keys(), "INVALID_BINDING")
        bound = {}
        for name, signature in expected.items():
            try:
                item = RuleLiteral.model_validate(parameters[name])
            except ValueError:
                raise B2Error("INVALID_BINDING") from None
            _require(item.signature() == signature, "INVALID_BINDING")
            bound[name] = item
        return bound


class Finding(Record):
    """A previously checked leaf outcome from the execution owner, never a raw fact."""

    name: Token
    state: Literal["TRUE", "FALSE", "EMPTY", "MISSING", "SKIPPED", "DENIED", "TIMEOUT", "CONFIG_ERROR",
                   "INCOMPLETE_PAGE", "READ_ERROR"]
    receipt: Token


class EvidenceSummary(Record):
    rule: B2Reference
    scope_ref: Token
    applicability: Annotated[tuple[Finding, ...], Field(max_length=48)] = ()
    judgment: Annotated[tuple[Finding, ...], Field(max_length=48)] = ()


@dataclass(frozen=True)
class Conclusion:
    rule: B2Reference
    constraint: str
    policy: str
    applicable: bool | None
    outcome: str | None
    failures: tuple[str, ...]
    missing: tuple[str, ...]
    counterevidence: tuple[str, ...]
    evidence: EvidenceSummary | None

    @property
    def supports_hard_condition(self):
        return self.constraint == "HARD" and not self.failures and self.outcome in ("SATISFIED", "NOT_APPLICABLE")


def _truth(clause, findings, policy):
    leaves = {n.name: n for n in clause if type(n) is not Logic}
    _require(len(findings) == len(leaves) and {f.name for f in findings} == leaves.keys(), "EVIDENCE_SHAPE")
    values = {}
    for item in findings:
        _require(item.state != "EMPTY" or type(leaves[item.name]) is RelationExists, "EVIDENCE_SHAPE")
        values[item.name] = {"TRUE": True, "FALSE": False, "EMPTY": False}.get(item.state)
    for node in clause:
        if type(node) is Logic:
            parts = [values[k] for k in node.children]
            if node.op == "NOT":
                value = None if parts[0] is None else not parts[0]
            else:
                decisive = node.op == "OR"
                value = decisive if decisive in parts else None if None in parts else not decisive
            values[node.name] = value
    result = values[clause[-1].name]
    if any(item.state == "SKIPPED" for item in findings):
        _require(policy == "STRONG_KLEENE" and result is not None, "INVALID_SHORT_CIRCUIT")
    if policy == "REQUIRE_COMPLETE" and any(item.state == "MISSING" for item in findings):
        return None
    return result


def summarize(contract: RuleContract, evidence: EvidenceSummary):
    """Check an already authorized trace. This pure contract cannot issue an execution permit."""
    expression = contract.expression
    evidence = EvidenceSummary.model_validate(evidence)
    _require(evidence.rule == contract.reference, "EVIDENCE_VERSION")
    leaves = evidence.applicability + evidence.judgment
    failures = tuple(dict.fromkeys(f.state for f in leaves if f.state in (
        "DENIED", "TIMEOUT", "CONFIG_ERROR", "INCOMPLETE_PAGE", "READ_ERROR")))
    if "DENIED" in failures:
        raise AuthorizationDenied()
    missing = tuple(f.name for f in leaves if f.state == "MISSING")
    negative = tuple(f.name for f in leaves if f.state in ("FALSE", "EMPTY"))
    if failures:
        return Conclusion(contract.reference, expression.constraint, expression.policy, None, None,
                          failures, missing, negative, None)
    if expression.applies is None:
        _require(not evidence.applicability, "EVIDENCE_SHAPE")
        applies = True
    else:
        applies = _truth(expression.applies, evidence.applicability, expression.policy)
    if applies is True:
        truth = _truth(expression.decision, evidence.judgment, expression.policy)
        result = {True: "SATISFIED", False: "UNSATISFIED", None: "UNKNOWN"}[truth]
    else:
        _require(not evidence.judgment, "UNEXPECTED_JUDGMENT")
        result = "NOT_APPLICABLE" if applies is False else "UNKNOWN"
    return Conclusion(contract.reference, expression.constraint, expression.policy, applies, result,
                      (), missing, negative, evidence)
