"""Resolve V3 metrics from authorized, immutable C1/A5/C2 source snapshots.

The catalog is supplied by the trusted host and scoped by evidence. It contains
no metric names, formula hashes, client-provided rows or approval decisions.
"""
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.b_cognition.b2_model import (
    B1Reference, Digest, MetricResourceRef, MetricSlice, Name, Record, Token, fingerprint,
)
from .domains.b_cognition.metric_checks import _SQL_NUMBERS
from .domains.b_cognition.metric_drafts import Arithmetic, Constant, Facts, Mapping, MetricIssue, Resource, Result
from .domains.b_cognition.metric_program import Part, WindowProof
from .domains.b_cognition.metric_reviews import canonical, checksum
from .domains.c_resources.c1_inputs import Selection
from .domains.c_resources.c2_model import ConfigRef


class Measure(Record):
    unit: Name
    scale: int = Field(ge=0, le=12)
    operations: tuple[Literal["SUM", "MIN", "MAX", "AVG", "COUNT", "COUNT_DISTINCT"], ...] = ()
    # Materialized results require a separately approved merge policy.
    merge: Literal["NONE", "SUM", "RATIO", "WEIGHTED_AVG", "DISTINCT"] = "NONE"
    numerator: str | None = None
    denominator: str | None = None


class SourceWindow(Record):
    subject: B1Reference
    mapping: Mapping
    config: ConfigRef
    resource: Resource
    root: Token
    mode: Literal["FACTS", "RESULT"]
    batch: Token
    observation: Token
    date_role: Token
    start: date
    end: date
    observed_at: AwareDatetime | None = None
    date_column: str | None = None
    period: Literal["WHOLE", "DAY", "MONTH"] = "WHOLE"
    grain: Token
    keys: Annotated[tuple[str, ...], Field(min_length=1, max_length=8)]
    result_grain: tuple[str, ...] = ()
    fixed: dict[str, str] = Field(default_factory=dict)
    disjoint: bool = False
    measures: dict[str, Measure]
    dimensions: dict[str, Name]
    groups: Annotated[tuple[tuple[str, ...], ...], Field(min_length=1, max_length=64)]
    filters: tuple[str, ...]
    condition_columns: tuple[str, ...] = ()
    scopes: Annotated[tuple[str, ...], Field(min_length=1, max_length=4096)]
    count: int = Field(ge=0, le=10000)
    content_digest: Digest
    valid_until: AwareDatetime


def require(condition, path="source", code="SOURCE_MISMATCH"):
    if not condition:
        raise MetricIssue(path, code)


def _match(source, window):
    if source.mode != window.mode:
        return False
    if isinstance(source, Result):
        return (source.resource == window.resource and source.measure in window.measures
                and (not source.mapping or source.mapping == window.mapping))
    return not source.mappings or source.mappings == [window.mapping]


def _measure(expr, column, window):
    if isinstance(expr, Constant):
        return None
    if isinstance(expr, Arithmetic):
        left = _measure(expr.left, column, window)
        right = _measure(expr.right, column, window)
        if expr.op in ("ADD", "SUB"):
            require(left and right and left.unit == right.unit, "source.expression", "SOURCE_UNIT")
            return Measure(unit=left.unit, scale=max(left.scale, right.scale))
        # Scaling by a dimensionless constant preserves the approved business unit.
        if expr.op == "MUL" and isinstance(expr.left, Constant):
            return right
        require(isinstance(expr.right, Constant), "source.expression", "SOURCE_UNIT")
        return left
    name = column(expr.field, numeric=expr.op not in ("COUNT", "COUNT_DISTINCT"))
    spec = window.measures.get(name)
    require(spec and expr.op in spec.operations, "source.expression", "SOURCE_MEASURE")
    if expr.op in ("COUNT", "COUNT_DISTINCT"):
        spec = Measure(unit="1", scale=0)
    require(not expr.unit or expr.unit == spec.unit, "source.expression", "SOURCE_UNIT")
    expr.unit = spec.unit
    return spec


def _resolve(wb, evidence, form, window):
    """Only exact B1 properties on a single reviewed class. Never infer joins."""
    require(window.valid_until > datetime.now(UTC) and window.start < window.end, code="SOURCE_EXPIRED")
    require(not window.observed_at or window.start <= window.observed_at.date() < window.end,
            "date_policy", "SOURCE_TIME")
    key = window.config.key
    require(key.mapping_id == window.mapping.mapping_id)
    wb._check_resource_actor(evidence)
    structure = wb._resources.structure(evidence, Selection(**window.resource.model_dump()))
    require(structure["kind"] == "RELATIONAL" and structure["digest"] == window.resource.digest)
    columns_by_name = {c["name"]: c for c in structure["columns"]}
    visible = set(columns_by_name)
    candidate = wb._mapping_candidate(evidence, form, window.mapping)
    require(wb._assets.find_by_professional_ref(evidence, ProfessionalRef(
        AssetKind.B1_MODEL, form.subject.model, form.subject.domain)) == key.asset_id)
    active = wb._mappings.runtime(evidence, key)["current"]
    require(active and active["config"] == window.config.model_dump() and active["status"] == "ACTIVE"
            and active["mapping_revision"] == window.mapping.revision
            and active["mapping_digest"] == window.mapping.mapping_digest
            and active["approval_ref"] == f"a5.release.{key.mapping_id}.{window.mapping.generation}")
    resource = window.resource
    require(dict(source_id=resource.source_id, resource_id=resource.resource_id,
                 source_revision=resource.source_revision, revision=resource.resource_revision) in candidate["resources"])
    items = candidate["items"]
    roots = [x for x in items if x["kind"] == "CLASS" and x["item_id"] == window.root
             and x["iri"] == form.subject.iri and x["resource_id"] == resource.resource_id]
    unique = {tuple(structure["primary_key"])}
    unique.update(tuple(c["name"] for c in k["columns"]) for k in structure.get("unique_keys", ())
                  if all(c["prefix"] is None for c in k["columns"]))
    require(len(roots) == 1 and tuple(roots[0]["keys"]) == window.keys and set(window.keys) <= visible
            and window.keys in unique,
            "source", "SOURCE_GRAIN")
    props = [x for x in items if x["kind"] == "DATA_PROPERTY" and x["subject"] == window.root]
    fields = {}

    def column(path, *, numeric=False):
        require(path.field and not path.steps, "source", "SOURCE_GRAIN")
        matches = [x for x in props if x["iri"] == path.field.iri and x["column"] in visible]
        require(len(matches) == 1, "source", "SOURCE_FIELD")
        name = matches[0]["column"]
        require(not numeric or columns_by_name[name]["data_type"].lower() in _SQL_NUMBERS,
                "source.expression", "SOURCE_MEASURE")
        return name

    source = form.source
    if isinstance(source, Facts):
        source.mappings = [window.mapping]
        measure = _measure(source.expression, column, window)
        dims = [column(d) for d in source.dimensions]
        date_key = column(source.date_field) if source.date_field else None
        require(window.period == "WHOLE" and not window.fixed)
    else:
        measure = window.measures[source.measure]
        source.mapping = window.mapping
        dims = source.dimensions
        date_key = source.date_column
        require(window.result_grain and (not source.grain or tuple(source.grain) == window.result_grain)
                and (not source.row_key or tuple(source.row_key) == window.keys), "source", "SOURCE_GRAIN")
        require(not source.batch or source.batch == window.batch)
        require(not source.fixed or source.fixed == window.fixed)
        require(not source.time_role or source.time_role == window.date_role)
        require("merge" not in source.model_fields_set or source.merge == measure.merge)
        require((not source.numerator or source.numerator == measure.numerator)
                and (not source.denominator or source.denominator == measure.denominator))
        source.batch, source.grain, source.row_key = window.batch, list(window.result_grain), list(window.keys)
        source.fixed, source.merge = window.fixed, measure.merge
        source.numerator, source.denominator = measure.numerator, measure.denominator
        columns = {source.measure, *dims, *source.grain, *source.fixed}
        columns.update(c for c in (date_key, source.numerator, source.denominator) if c)
        require(columns <= visible and columns <= {p["column"] for p in props}.union(window.keys),
                "source", "SOURCE_FIELD")
        require(source.merge in ("NONE", "DISTINCT") or window.disjoint, "source.merge", "SOURCE_GRAIN")
        require(window.period == "WHOLE" or date_key in source.grain and window.observed_at is None,
                "source.date_column", "SOURCE_TIME")
        require(window.period != "MONTH" or window.start.day == window.end.day == 1,
                "source.date_column", "SOURCE_TIME")
        if date_key:
            source.time_role = window.date_role
    require(date_key == window.date_column, "date_policy", "SOURCE_TIME")
    require(measure and (not form.unit or form.unit == measure.unit), "unit", "SOURCE_UNIT")
    require(form.scale in (None, measure.scale) and (form.output == "decimal" or not measure.scale),
            "scale", "SOURCE_PRECISION")
    form.unit, form.scale = measure.unit, measure.scale
    form.execution_version = 3
    if form.date_policy == "UNSET":
        form.date_policy = "FIELD" if date_key else "NONE"
    require(len(dims) == len(set(dims)) and set(dims) <= window.dimensions.keys(),
            "source.dimensions", "SOURCE_GRAIN")
    axes = {col: f"d{i}" for i, col in enumerate(dims)}
    groups = tuple(tuple(axes[c] for c in group) for group in window.groups if set(group) <= axes.keys())
    require(groups, "source.dimensions", "SOURCE_GRAIN")
    checks = wb._inspect(evidence, form, candidate=candidate, structure=structure)
    if checks["issues"]:
        return checks, None
    if isinstance(source, Facts):
        approved = {*window.measures, *window.dimensions, *window.condition_columns, *window.keys, date_key}
        approved.intersection_update(visible)
        ids = {x["item_id"] for x in props if x["column"] in approved}
        for field in checks["fields"]:
            found = [c for c in field["mapping_candidates"] if c["item_id"] in ids]
            require(len(found) == 1, field["path"], "SOURCE_FIELD")
            if ".where." in field["path"]:
                require(found[0]["column"] in window.condition_columns, field["path"], "SOURCE_FIELD")
            fields[field["path"]] = found[0]["item_id"]
    ref = MetricResourceRef(**resource.model_dump(exclude={"digest"}), mapping_id=window.mapping.mapping_id,
                            mapping_revision=window.mapping.revision)
    part = Part(name=window.root, resource=ref, keys=window.keys, fields=fields, scopes=window.scopes,
                count=window.count, coverage=fingerprint(window), content_digest=window.content_digest)
    proof = WindowProof(mode=window.mode, form_digest=checksum(canonical(form)), batch=window.batch,
                        observation=window.observation, valid_until=window.valid_until,
                        config_asset=window.config.key.asset_id, config_revision=window.config.revision,
                        config_digest=window.config.digest, period=window.period, disjoint=window.disjoint,
                        requested=MetricSlice(date_role=window.date_role, grain=window.grain, unit=form.unit,
                                              start=window.start, end=window.end, observed_at=window.observed_at),
                        collections=(part,), groups=groups, filters=tuple(axes[c] for c in window.filters if c in axes),
                        labels={key: window.dimensions[col] for col, key in axes.items()})
    return checks, proof


SOURCE_MESSAGES = {
    "SOURCE_MISSING": "未找到可用的已审核来源，请核对统计对象、度量和映射。",
    "SOURCE_CHANGED": "来源或审核范围已变化，请重新检查并保存草稿后再发布。",
    "SOURCE_AMBIGUOUS": "存在多个匹配来源，请先在数据映射中核实适用范围。",
    "SOURCE_FIELD": "引用属性没有唯一的可用来源，请核对字段映射。",
    "SOURCE_MEASURE": "当前来源未核准该度量或计算方式，请核对计算定义。",
    "SOURCE_UNIT": "无法确定唯一的计算单位，请核对公式和来源计量口径。",
    "SOURCE_PRECISION": "计算精度与已审核来源不一致，请核对度量。",
    "SOURCE_GRAIN": "统计粒度、行键或维度不匹配，请核对分析范围。",
    "SOURCE_TIME": "统计日期与来源时间口径不一致，请核对日期选择。",
    "SOURCE_EXPIRED": "来源审核已过期或时间范围无效，请联系资源负责人。",
    "SOURCE_MISMATCH": "来源结构、批次或运行配置已变化，请重新核对数据映射。",
}


class WindowAuthority:
    """Trusted host adapter. The catalog returns complete, authorized source metadata only."""

    def __init__(self, approvals, catalog, legacy=None):
        self.grant_for = approvals.grant_for
        self.authorized = approvals.authorized
        self.catalog = catalog
        self.legacy = legacy

    def resolve(self, wb, evidence, data):
        form = data.model_copy(deep=True)
        candidates = [w for w in self.catalog(evidence) if w.subject == form.subject and _match(form.source, w)]
        require(candidates, code="SOURCE_MISSING")
        require(len(candidates) == 1, code="SOURCE_AMBIGUOUS")
        checks, proof = _resolve(wb, evidence, form, candidates[0])
        return form, checks, proof

    def prove(self, evidence, form, config, *, workbench):
        resolved, checks, proof = self.resolve(workbench, evidence, form)
        require(resolved == form and not checks["issues"] and proof
                and (proof.config_asset, proof.config_revision, proof.config_digest)
                == (config.key.asset_id, config.revision, config.digest))
        return proof, checks

    def current(self, evidence, proof):
        if not isinstance(proof, WindowProof):
            return bool(self.legacy and self.legacy.current(evidence, proof))
        return (proof.valid_until > datetime.now(UTC) and len(proof.collections) == 1
                and any(fingerprint(w) == proof.collections[0].coverage for w in self.catalog(evidence)))

    def read(self, *args, **kwargs):
        require(self.legacy)
        return self.legacy.read(*args, **kwargs)

    def record(self, *args):
        require(self.legacy)
        return self.legacy.record(*args)
