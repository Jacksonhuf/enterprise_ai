"""B2 V3: immutable definition and a separately reviewed, bounded source window."""

from datetime import datetime
import json
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from .b2_model import (B2Error, Digest, Metric, MetricFactsSource, MetricFactSet, MetricProgram, MetricResourceRef,
                       MetricResultSource, MetricSlice, MetricSlicePolicy, MetricSourceBinding, MetricSourceSelection,
                       Name, ProgramInput, Record, ReviewedMetricSource, Revision, Token, fingerprint)
from .metric_drafts import Facts, MetricIssue


class Part(Record):
    name: Token
    resource: MetricResourceRef
    keys: Annotated[tuple[str, ...], Field(min_length=1, max_length=8)]
    # B1 checked field position -> A5 data item. RESULT uses approved physical column names.
    fields: dict[str, str] = Field(max_length=128)
    scopes: Annotated[tuple[str, ...], Field(min_length=1, max_length=4096)]
    count: int = Field(ge=0, le=10000)
    coverage: Digest
    content_digest: Digest


class WindowProof(Record):
    schema_version: Literal[3] = 3
    mode: Literal["FACTS", "RESULT"]
    form_digest: Digest
    config_asset: Token
    config_revision: Revision
    config_digest: Digest
    requested: MetricSlice
    observation: Token
    batch: Token
    collections: Annotated[tuple[Part, ...], Field(min_length=1, max_length=8)]
    groups: Annotated[tuple[tuple[Token, ...], ...], Field(min_length=1, max_length=64)]
    filters: tuple[Token, ...] = ()
    labels: dict[Token, Name] = Field(default_factory=dict, max_length=16)
    # Approved calendar grain of a materialized result. WHOLE forbids partial reads.
    period: Literal["WHOLE", "DAY", "MONTH"] = "WHOLE"
    disjoint: bool = False
    valid_until: AwareDatetime


def parameters(source):
    args = {}
    if source.get("date_field") or source.get("date_column"):
        args = {"start": "date", "end": "date"}

    def walk(node):
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            if set(node) == {"parameter", "datatype"}:
                key = node["parameter"]
                if (key in ("start", "end") or key.startswith("d") and key[1:].isdigit()
                        or args.setdefault(key, node["datatype"]) != node["datatype"]):
                    raise MetricIssue("source", "PARAMETER_CONFLICT")
            else:
                for value in node.values():
                    walk(value)
    if source["mode"] == "FACTS":
        walk(source)
    return tuple(ProgramInput(name=k, datatype=v) for k, v in sorted(args.items()))


def definition(form):
    source = form.source.model_dump(mode="json", exclude_none=True)
    if form.output == "decimal" and form.scale is None:
        raise MetricIssue("scale", "REQUIRED")
    program = MetricProgram(source_json=json.dumps(source, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                            output=form.output, scale=form.scale if form.output == "decimal" else None,
                            inputs=parameters(source))
    dims = tuple(f"d{i}" for i in range(len(source.get("dimensions", []))))
    return Metric(name=form.name, domain=form.domain, unit=form.unit, references=(form.subject,),
                  definition=form.definition.strip() or f"{form.name}（{form.unit}）",
                  population=form.subject.iri, time_basis="按已审范围及声明的时间角色",
                  conditions="固定条件、单项条件与使用时过滤分别核验", dimensions=dims,
                  formula="受审明细表达式 V3" if isinstance(form.source, Facts) else "受审结果及合并策略 V3",
                  program=program)


def require(ok):
    if not ok:
        raise B2Error("BINDING_REQUIRED")


def leaves(node, path="source.expression"):
    if "left" in node:
        yield from leaves(node["left"], path + ".left")
        yield from leaves(node["right"], path + ".right")
    elif "id" in node:
        yield path, node


def validate_layout(form, proof, checks, items):
    """Each aggregate has exactly one approved set. Shared filters/axes must bind in every set."""
    src = form.source
    if proof.mode == "RESULT":
        require(len(proof.collections) == 1)
        part = proof.collections[0]
        require(src.merge in ("NONE", "DISTINCT") or proof.disjoint)
        if proof.period != "WHOLE":
            require(src.date_column in src.grain and proof.requested.observed_at is None)
            if proof.period == "MONTH":
                require(proof.requested.start.day == proof.requested.end.day == 1)
        cols = {src.measure, *src.dimensions, *src.grain, *src.fixed}
        cols.update(x for x in (src.date_column, src.numerator, src.denominator) if x)
        require(not part.fields and list(part.keys) == src.row_key and proof.batch == src.batch
                and all(getattr(part.resource, k) == v for k, v in src.resource.model_dump(exclude={"digest"}).items())
                and cols <= items and (not src.time_role or src.time_role == proof.requested.date_role))
        return
    paths = {item["path"]: item for item in checks["fields"]}
    require(proof.period == "WHOLE")
    common = {key for key in paths if not key.startswith("source.expression.")}
    terms = dict(leaves(src.expression.model_dump(exclude_none=True)))
    seen = set()
    for part in proof.collections:
        roots = {i["item_id"] for i in items if i["kind"] == "CLASS"
                 and i["resource_id"] == part.resource.resource_id and tuple(i["keys"]) == part.keys}
        require(roots and set(part.fields.values()) <= {i["item_id"] for i in items
                if i["kind"] == "DATA_PROPERTY" and i["subject"] in roots})
        own = {term for term in terms if term + ".field" in part.fields}
        expected = common.union(k for k in paths if any(k.startswith(term + ".") for term in own))
        require(own and not seen.intersection(own) and expected == part.fields.keys())
        seen.update(own)
        for path, item_id in part.fields.items():
            require(any(c["item_id"] == item_id and c["resource_id"] == part.resource.resource_id
                        and c["mapping_id"] == part.resource.mapping_id for c in paths[path]["mapping_candidates"]))
    require(seen == terms.keys())


def bind(form, proof, metric, mapping, start: datetime, deadline):
    requested = proof.requested
    dims = {f"d{i}" for i in range(len(form.source.dimensions))}
    require(proof.mode == form.source.mode and requested.unit == form.unit and not requested.arguments
            and requested.start < requested.end and len(set(proof.groups)) == len(proof.groups)
            and all(len(set(g)) == len(g) and set(g) <= dims for g in proof.groups)
            and len(set(proof.filters)) == len(proof.filters) and set(proof.filters) <= dims
            and proof.labels.keys() <= dims and (proof.mode == "FACTS" or proof.labels.keys() == dims)
            and len(set(proof.labels.values())) == len(proof.labels)
            and len({p.name for p in proof.collections}) == len(proof.collections)
            and sum(p.count for p in proof.collections) <= 10000)
    for part in proof.collections:
        require((part.resource.mapping_id, part.resource.mapping_revision) == (mapping.mapping_id, mapping.revision)
                and all(key.strip() for key in part.keys)
                and len(set(part.scopes)) == len(part.scopes) and all(s.strip() for s in part.scopes)
                and len(set(part.keys)) == len(part.keys))
    if proof.mode == "FACTS":
        source = MetricFactsSource(collections=tuple(
            MetricFactSet(name=p.name, resource=p.resource, grain=requested.grain, keys=p.keys,
                          time_role=requested.date_role, unit=form.unit) for p in proof.collections))
    else:
        source = MetricResultSource(resource=proof.collections[0].resource, result_slice=requested,
                                    contribution_proof_ref=proof.collections[0].coverage)
    policy = MetricSlicePolicy(**requested.model_dump(exclude={"arguments", "observed_at"}))
    review = ReviewedMetricSource(reference=metric.reference, policy=policy, source=source,
        selection=MetricSourceSelection(mode=proof.mode, binding_id=fingerprint(proof)),
        review_ref=fingerprint(proof), valid_from=start, valid_until=min(proof.valid_until, deadline))
    from .b2_validation import validate_metric_slice, validate_metric_source
    validate_metric_slice(definition(form), requested, policy)
    validate_metric_source(requested, review.selection, source)
    return MetricSourceBinding(metric=metric, reviewed=review, generations=((mapping.mapping_id, mapping.generation),))
