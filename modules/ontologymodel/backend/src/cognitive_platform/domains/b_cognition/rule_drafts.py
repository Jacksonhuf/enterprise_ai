"""B2.3 editing projection. Never a formal rule, approval or executable request."""

from dataclasses import replace
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AfterValidator, Field, model_validator

from cognitive_platform.shared.security_context import CallMode

from .b1_references import Step
from .b2_model import B1Reference, B2Reference, Definition, Parameter, Revision, RuleInput, RuleLiteral, Token
from .drafts import Draft, DraftError, DraftService
from .metric_drafts import FieldPath, MetricBase, MetricQuery, Text
from .workbench_input import Input


KIND = "B2_RULE"
Note = Annotated[str, Field(max_length=2000), AfterValidator(Definition.plain_text)]
Steps = Annotated[list[Step], Field(max_length=8)]
Quantifier = Literal["ANY", "ALL", "NONE"]
Compare = Literal["EQ", "NE", "LT", "LE", "GT", "GE"]


class RuleIssue(DraftError):
    def __init__(self, path, code="INVALID_REQUEST"):
        super().__init__(code)
        self.path = path


class RuleQuery(MetricQuery):
    position: Literal["applies", "decision"]
    kind: Literal["METRIC", "RULE"]


class Attribute(FieldPath):
    source: Literal["FIELD"]
    quantifier: Quantifier | None = None


class Dependency(Input):
    reference: B2Reference
    steps: Steps = Field(default_factory=list)
    bindings: dict[Token, Token] = Field(default_factory=dict, max_length=16)


class MetricValue(Dependency):
    source: Literal["METRIC"]


Operand = Annotated[Attribute | MetricValue | Parameter | RuleLiteral, Field(discriminator="source")]


class Predicate(Input):
    op: Literal["EQ", "NE", "LT", "LE", "GT", "GE", "IN", "CONTAINS", "IS_NULL", "NOT_NULL"]
    left: Operand
    right: Operand | Annotated[list[RuleLiteral], Field(min_length=1, max_length=64)] | None = None

    @model_validator(mode="after")
    def shape(self):
        if ((self.op in ("IS_NULL", "NOT_NULL")) != (self.right is None)
                or (self.op == "IN") != isinstance(self.right, list)):
            raise ValueError("Invalid comparison")
        return self


class Exists(Input):
    op: Literal["EXISTS", "NOT_EXISTS"]
    steps: Steps = Field(min_length=1)


class Child(Dependency):
    op: Literal["RULE"]
    expected: Literal["SATISFIED", "UNSATISFIED"]


class Junction(Input):
    op: Literal["AND", "OR", "NOT"]

    @model_validator(mode="after")
    def arity(self):
        if (self.op == "NOT") != (len(self.args) == 1):
            raise ValueError("Invalid boolean arity")
        return self


class Logic(Junction):
    args: list["Condition"] = Field(min_length=1, max_length=16)


Condition = Annotated[Predicate | Exists | Child | Logic, Field(discriminator="op")]


class GroupRef(Input):
    op: Literal["GROUP"]
    id: Token


class Combination(Junction):
    args: list["Formula"] = Field(min_length=1, max_length=16)


Formula = Annotated[GroupRef | Combination, Field(discriminator="op")]


class Group(Input):
    id: Token
    name: Text | None = None
    subject: B1Reference | None = None
    steps: Steps = Field(default_factory=list)
    quantifier: Quantifier | None = None
    applies: Condition | None = None
    mode: Literal["DIRECT", "COUNT"] = "DIRECT"
    test: Condition | None = None
    count_op: Compare | None = None
    count: int | None = Field(default=None, ge=0, le=2**63 - 1)


class InputRole(RuleInput):
    purpose: Text | None = None
    source_note: Text | None = None


class RuleForm(Input):
    kind: Literal["B2_RULE"]
    name: Text
    domain: Token
    definition: Note = ""
    source_note: Note = ""
    subject: B1Reference | None = None
    constraint: Literal["HARD", "SOFT"] | None = None
    inputs: list[InputRole] = Field(default_factory=list, max_length=16)
    applies: Condition | None = None
    groups: list[Group] = Field(default_factory=list, max_length=16)
    combination: Formula | None = None

    @model_validator(mode="before")
    @classmethod
    def bounded(cls, data):
        stack = [(data, 0)]
        nodes = 0
        while stack:
            value, depth = stack.pop()
            if depth > 26 or nodes > 768:
                raise ValueError("Rule too large")
            if isinstance(value, (dict, list)):
                nodes += 1
                stack.extend((v, depth + 1) for v in (value.values() if isinstance(value, dict) else value))
        return data


class RuleSave(RuleForm):
    draft_id: Token | None = None
    expected_draft_revision: Revision | None = None
    base: MetricBase | None = None

    @model_validator(mode="after")
    def selectors(self):
        if (self.draft_id is None) != (self.expected_draft_revision is None) or self.base and self.draft_id:
            raise ValueError("Choose a draft revision or formal version")
        return self

    def form(self):
        return RuleForm.model_validate(self.model_dump(exclude_none=True, include=set(RuleForm.model_fields)))


class RuleDrafts(DraftService):
    _mode = CallMode.DELEGATED

    def _draft_actions(self, evidence, tenant, draft_id):
        actions = super()._draft_actions(evidence, tenant, draft_id)
        return actions if self._activate else tuple(a for a in actions if a != "publish")

    def actions(self, evidence, doc):
        return self._draft_actions(evidence, doc.tenant, doc.id)

    def formal_access(self, evidence, asset_id, revision):
        tenant, _ = self.actor(evidence)
        self._allow(evidence, "formal.read", tenant, f"asset/{asset_id}", f"version/{revision}")

    def save_rule(self, evidence, data, form, original, key, rid):
        action = "save" if data.draft_id else "revise" if data.base else "create"
        body = (data.name, data.domain, KIND, data.base.asset_id if data.base else None,
                data.model_dump(exclude_none=True))

        def apply(previous, tenant, user):
            doc = previous or original
            if not doc:
                uid = uuid4().hex
                doc = Draft(uid, tenant, user, user, data.name, data.domain, KIND, "", (), object_id=uid)
            if doc.domain != form.domain:
                raise DraftError("INVALID_REQUEST")
            return replace(doc, name=data.name, editor=user, content=form.model_dump_json(exclude_none=True),
                           revision=previous.revision + 1 if previous else 1)

        return self._write(evidence, action, data.draft_id, data.expected_draft_revision, key, body, apply,
                           client_id=rid, kind=KIND, domain=data.domain)

    def search(self, evidence, data):
        tenant, _ = self.actor(evidence)
        query = data.query.strip().casefold()
        with self._repository.transaction(readonly=True) as store:
            rows = []
            for entry in store.entries(tenant):
                doc = entry.doc
                if entry.published or doc.kind != KIND or doc.domain != data.domain or query not in doc.name.casefold():
                    continue
                actions = self.actions(evidence, doc)
                if "read" in actions:
                    rows.append(dict(name=doc.name, domain=doc.domain, kind=KIND, draft_id=doc.id,
                                     draft_revision=doc.revision, display_status="PENDING", allowed_actions=actions))
        rows.sort(key=lambda r: (r["name"].casefold(), r["draft_id"]))
        return dict(can_create=self.can_create(evidence, data.domain, KIND), total=len(rows),
                    limit=data.limit, offset=data.offset, items=rows[data.offset:data.offset + data.limit])
