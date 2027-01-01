"""B2.2 authoring values. A saved intent is never an executable acquisition."""

from dataclasses import replace
import json
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AfterValidator, Field, model_validator

from cognitive_platform.shared.security_context import CallMode

from .b1_references import Step
from .b2_model import B1Reference, Definition, Digest, Name, Revision, Token
from .drafts import Draft, DraftError, DraftService
from .workbench_input import Input


KIND = "B2_METRIC"
Text = Annotated[Name, AfterValidator(Definition.plain_text)]
Number = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]{0,29})(\.[0-9]{1,12})?$")]
ResourceId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
DataType = Literal["integer", "decimal", "date", "dateTime", "string", "boolean"]


class MetricIssue(DraftError):
    def __init__(self, path, code):
        super().__init__(code)
        self.path = path


class MetricBase(Input):
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: Revision
    digest: Digest
    lifecycle_revision: Revision


class MetricHistory(Input):
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    after_revision: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class MetricQuery(Input):
    domain: Token
    query: str = Field(default="", max_length=160)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class Mapping(Input):
    mapping_id: Token
    revision: Revision
    mapping_digest: Digest
    generation: Revision


class Resource(Input):
    source_id: ResourceId
    source_revision: Revision
    resource_id: ResourceId
    resource_revision: Revision
    digest: Digest


class Result(Input):
    mode: Literal["RESULT"]
    resource: Resource | None = None
    mapping: Mapping | None = None
    measure: Text | None = None
    dimensions: list[Text] | None = Field(default=None, max_length=16)
    grain: list[Text] = Field(default_factory=list, max_length=16)
    row_key: list[Text] = Field(default_factory=list, max_length=8)
    date_column: Text | None = None
    time_role: Text | None = None
    batch: Text | None = None
    fixed: dict[Text, Text] = Field(default_factory=dict, max_length=16)
    merge: Literal["NONE", "SUM", "RATIO", "WEIGHTED_AVG", "DISTINCT"] = "NONE"
    numerator: Text | None = None
    denominator: Text | None = None


class FieldPath(Input):
    steps: list[Step] = Field(default_factory=list, max_length=8)
    field: B1Reference | None = None
    unresolved: Text | None = None

    @model_validator(mode="after")
    def target(self):
        if self.unresolved and (self.steps or self.field) or not (self.unresolved or self.steps or self.field):
            raise ValueError("Choose a field, related object or unresolved label")
        return self


class Parameter(Input):
    parameter: Token
    datatype: DataType


class Compare(Input):
    op: Literal["EQ", "NE", "LT", "LE", "GT", "GE", "IN", "CONTAINS", "IS_NULL", "NOT_NULL"]
    field: FieldPath
    value: Text | bool | int | Parameter | FieldPath | list[Text] | None = None
    quantifier: Literal["ANY", "ALL"] | None = None

    @model_validator(mode="after")
    def operands(self):
        if (self.op in ("IS_NULL", "NOT_NULL")) != (self.value is None):
            raise ValueError("Missing or unexpected operand")
        if (self.op == "IN") != isinstance(self.value, list) or isinstance(self.value, list) and not 1 <= len(self.value) <= 64:
            raise ValueError("Expected a bounded set")
        return self


class Logic(Input):
    op: Literal["AND", "OR", "NOT"]
    args: list["Condition"] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def arity(self):
        if (self.op == "NOT") != (len(self.args) == 1):
            raise ValueError("Invalid boolean arity")
        return self


Condition = Annotated[Compare | Logic, Field(discriminator="op")]


class Aggregate(Input):
    op: Literal["SUM", "AVG", "MIN", "MAX", "COUNT", "COUNT_DISTINCT"]
    id: Token
    field: FieldPath
    where: Condition | None = None
    unit: Text | None = None
    collection: Literal["INDEPENDENT", "DEDUPLICATE"] | None = None
    keys: list[FieldPath] = Field(default_factory=list, max_length=8)


class Constant(Input):
    op: Literal["NUMBER"]
    value: Number


class Arithmetic(Input):
    op: Literal["ADD", "SUB", "MUL", "DIV"]
    left: "Expression"
    right: "Expression"


Expression = Annotated[Aggregate | Constant | Arithmetic, Field(discriminator="op")]


class Facts(Input):
    mode: Literal["FACTS"]
    expression: Expression | None = None
    where: Condition | None = None
    dimensions: list[FieldPath] = Field(default_factory=list, max_length=16)
    date_field: FieldPath | None = None
    mappings: list[Mapping] = Field(default_factory=list, max_length=16)
    missing: Literal["UNKNOWN"] = "UNKNOWN"


class MetricForm(Input):
    kind: Literal["B2_METRIC"]
    execution_version: Literal[3] | None = Field(default=None, exclude_if=lambda value: value is None)
    name: Text
    domain: Token
    definition: Annotated[str, Field(max_length=2000), AfterValidator(Definition.plain_text)] = ""
    subject: B1Reference | None = None
    output: Literal["decimal", "integer"] = "decimal"
    unit: Text | None = None
    scale: int | None = Field(default=None, ge=0, le=12)
    date_policy: Literal["UNSET", "NONE", "FIELD"] = "UNSET"
    source: Annotated[Result | Facts, Field(discriminator="mode")] | None = None

    @model_validator(mode="before")
    @classmethod
    def bounded(cls, data):
        if not isinstance(data, dict):
            return data
        stack = [(data.get("source"), 0)]
        count = 0
        while stack:
            item, depth = stack.pop()
            if depth > 32 or count > 512:
                raise MetricIssue("source", "INVALID_REQUEST")
            if isinstance(item, (dict, list)):
                count += 1
                stack.extend((v, depth + 1) for v in (item.values() if isinstance(item, dict) else item))
        return data


class MetricSave(MetricForm):
    draft_id: Token | None = None
    expected_draft_revision: Revision | None = None
    base: MetricBase | None = None

    @model_validator(mode="after")
    def selectors(self):
        if (self.draft_id is None) != (self.expected_draft_revision is None) or self.base and self.draft_id:
            raise ValueError("Choose a draft revision or formal version")
        return self

    def form(self):
        return MetricForm.model_validate(self.model_dump(exclude_unset=True, include=set(MetricForm.model_fields)))


def stored_metric(content):
    """The snapshot fingerprint is internal to the working copy, never a client approval."""
    data = json.loads(content)
    pin = data.pop("_source_snapshot", None)
    return MetricForm.model_validate(data), pin


class MetricDrafts(DraftService):
    _mode = CallMode.DELEGATED

    def _draft_actions(self, evidence, tenant, draft_id):
        actions = super()._draft_actions(evidence, tenant, draft_id)
        return actions if self._activate else tuple(a for a in actions if a != "publish")

    def formal_access(self, evidence, base):
        tenant, _ = self.actor(evidence)
        self._allow(evidence, "formal.read", tenant, f"asset/{base.asset_id}", f"version/{base.revision}")

    def save_metric(self, evidence, data, form, formal, key, rid, *, snapshot=None):
        action = "save" if data.draft_id else "revise" if data.base else "create"
        body = (data.name, data.domain, KIND, data.base.asset_id if data.base else None,
                data.model_dump(exclude_none=True))

        def apply(previous, tenant, user):
            doc = previous
            if data.base:
                doc = formal(evidence, data.base)[0]
                if doc.domain != data.domain:
                    raise DraftError("INVALID_REQUEST")
            if not doc:
                uid = uuid4().hex
                doc = Draft(uid, tenant, user, user, data.name, data.domain, KIND, "", (), object_id=uid)
            content = form.model_dump_json(exclude_none=True)
            if snapshot:
                content = json.dumps(dict(json.loads(content), _source_snapshot=snapshot),
                                     ensure_ascii=False, separators=(",", ":"))
            return replace(doc, name=data.name, editor=user, content=content,
                           revision=previous.revision + 1 if previous else 1)

        return self._write(evidence, action, data.draft_id, data.expected_draft_revision, key, body, apply,
                           client_id=rid, kind=KIND, domain=data.domain)

    facts_enabled = False

    def supported(self, actions, form):
        if self.facts_enabled and isinstance(form.source, Facts) and len(form.source.mappings) == 1:
            return actions
        if isinstance(form.source, Result) and form.source.mapping:
            return actions
        return tuple(a for a in actions if a != "publish")

    def actions(self, evidence, doc):
        actions = self._draft_actions(evidence, doc.tenant, doc.id)
        return self.supported(actions, stored_metric(doc.content)[0]) if "publish" in actions else actions

    def search(self, evidence, data):
        tenant, _ = self.actor(evidence)
        query = data.query.strip().casefold()
        with self._repository.transaction(readonly=True) as store:
            rows = []
            for entry in store.entries(tenant):
                doc = entry.doc
                if (entry.published or doc.kind != KIND or doc.domain != data.domain
                        or query not in doc.name.casefold()):
                    continue
                actions = self.actions(evidence, doc)
                if "read" in actions:
                    rows.append(dict(name=doc.name, domain=doc.domain, kind=KIND, draft_id=doc.id,
                                     draft_revision=doc.revision, display_status="PENDING", allowed_actions=actions))
        rows.sort(key=lambda r: (r["name"].casefold(), r["draft_id"]))
        return dict(can_create=self.can_create(evidence, data.domain, KIND), total=len(rows),
                    limit=data.limit, offset=data.offset, items=rows[data.offset:data.offset + data.limit])
