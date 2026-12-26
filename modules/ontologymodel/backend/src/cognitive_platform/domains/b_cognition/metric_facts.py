"""The bounded V2 quantity profile for independently covered FACTS operands."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AwareDatetime, Field

from .b2_model import (B2Error, Digest, Input, Metric, MetricFactSet, MetricFactsSource, MetricSlice,
                       MetricSlicePolicy, MetricSourceBinding, MetricSourceSelection, QuantityCalculation,
                       Record, ReviewedMetricSource, Revision, Token, fingerprint)
from .b2_validation import validate_metric_slice, validate_metric_source
from .metric_drafts import Aggregate, Arithmetic, MetricIssue


class CollectionProof(Record):
    declaration: MetricFactSet
    item_id: Token
    coverage: Digest
    scopes: Annotated[tuple[Token, ...], Field(min_length=1, max_length=4096)]
    count: Annotated[int, Field(ge=0)]
    keys_digest: Digest
    content_digest: Digest


class FactProof(Record):
    """Issued by the owner after verifying the full form, filters, keys and covered snapshot."""
    form_digest: Digest
    config_asset: Token
    config_revision: Revision
    config_digest: Digest
    requested: MetricSlice
    observation: Token
    snapshot: Digest
    captured_at: AwareDatetime
    valid_until: AwareDatetime
    collections: Annotated[tuple[CollectionProof, ...], Field(min_length=2, max_length=3)]


def operands(form):
    tree = form.source.expression
    if isinstance(tree, Arithmetic) and tree.op == "MUL":
        terms, paths, units = (tree.left, tree.right), ("left", "right"), (form.unit, "1")
    elif (isinstance(tree, Arithmetic) and tree.op == "ADD"
          and isinstance(tree.left, Arithmetic) and tree.left.op == "SUB"):
        terms = tree.left.left, tree.left.right, tree.right
        paths, units = ("left.left", "left.right", "right"), (form.unit,) * 3
    else:
        raise MetricIssue("source.expression", "BINDING_REQUIRED")
    for node, path, unit in zip(terms, paths, units, strict=True):
        if (not isinstance(node, Aggregate) or node.op != "SUM" or node.collection != "INDEPENDENT"
                or node.unit != unit or not node.field.field):
            raise MetricIssue("source.expression." + path, "BINDING_REQUIRED")
    return terms


def fact_definition(form):
    terms = operands(form)
    names = tuple(t.id for t in terms)
    scale = 0 if form.output == "integer" else form.scale
    if scale is None:
        raise MetricIssue("scale", "INCOMPLETE_DEFINITION")
    conversion = len(names) == 2
    formula = (f"SUM({names[0]}) × {names[1]}" if conversion
               else f"SUM({names[0]}) − SUM({names[1]}) + SUM({names[2]})")
    return Metric(name=form.name, domain=form.domain, unit=form.unit, references=(form.subject,),
                  definition=form.definition.strip() or f"{form.name}（{form.unit}）按独立集合汇总后计算",
                  population=form.subject.iri, time_basis="共同观察点及核准切片",
                  conditions="按来源审核范围及各运算项过滤", formula=formula,
                  calculation=QuantityCalculation(operation="CONVERT_NET" if conversion else "SUM_DIFFERENCE_PLUS_SUM",
                                                  operands=names, scale=scale))


def validate_fields(form, checks, proof):
    fields = {field["path"]: field["mapping_candidates"] for field in checks["fields"]}
    paths = ("left", "right") if len(operands(form)) == 2 else ("left.left", "left.right", "right")
    if len(proof.collections) != len(paths):
        raise B2Error("BINDING_REQUIRED")
    for part, suffix in zip(proof.collections, paths, strict=True):
        path = f"source.expression.{suffix}.field"
        resource = part.declaration.resource
        candidates = fields.get(path, ())
        if len(candidates) != 1 or (candidates[0]["item_id"], candidates[0]["resource_id"],
                                    candidates[0]["mapping_id"]) != (
                part.item_id, resource.resource_id, resource.mapping_id):
            raise MetricIssue(path, "BINDING_REQUIRED")
    arguments = {a.name: a.datatype for a in proof.requested.arguments}
    if any(arguments.get(name) != datatype for name, datatype in checks["parameters"].items()):
        raise B2Error("BINDING_REQUIRED")


def fact_binding(form, proof, metric, start, deadline):
    mapping, = form.source.mappings
    requested = proof.requested
    args = requested.arguments
    if (requested.observed_at is None or proof.captured_at > datetime.now(UTC)
            or len({p.coverage for p in proof.collections}) != len(proof.collections)
            or requested.unit != form.unit or any(a.datatype not in ("string", "date") for a in args)
            or len({a.name for a in args}) != len(args)):
        raise B2Error("BINDING_REQUIRED")
    terms = operands(form)
    if len(terms) != len(proof.collections) or (len(terms) == 2 and proof.collections[1].count != 1):
        raise B2Error("BINDING_REQUIRED")
    for term, part in zip(terms, proof.collections, strict=True):
        item = part.declaration
        if ((item.name, item.unit, item.grain, item.time_role) != (
                term.id, term.unit, requested.grain, requested.date_role)
                or (item.resource.mapping_id, item.resource.mapping_revision) != (mapping.mapping_id, mapping.revision)
                or set(item.dimensions) != {a.name for a in args} or len(set(part.scopes)) != len(part.scopes)):
            raise B2Error("BINDING_REQUIRED")
    source = MetricFactsSource(collections=tuple(part.declaration for part in proof.collections))
    selection = MetricSourceSelection(mode="FACTS", binding_id="b2.facts." + metric.reference.object_id)
    policy = MetricSlicePolicy(**requested.model_dump(exclude={"arguments", "observed_at"}),
                               requires_observation=True, inputs=tuple(Input(name=a.name, datatype=a.datatype) for a in args))
    validate_metric_slice(fact_definition(form), requested, policy)
    validate_metric_source(requested, selection, source, fact_definition(form).calculation)
    review = ReviewedMetricSource(reference=metric.reference, selection=selection, source=source, policy=policy,
                                  valid_from=start, valid_until=min(proof.valid_until, deadline),
                                  review_ref=fingerprint(proof))
    return MetricSourceBinding(metric=metric, reviewed=review, generations=((mapping.mapping_id, mapping.generation),))
