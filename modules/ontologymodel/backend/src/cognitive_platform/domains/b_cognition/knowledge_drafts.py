"""B3 narrative editing. Paragraphs stay separate from exact, permission-filtered targets."""

from dataclasses import replace
from typing import Literal
from uuid import uuid4

from pydantic import Field, field_validator, model_validator

from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode

from .b1_references import Candidates
from .b2_model import Name, Token, Revision
from .b3_model import DEFINITIONS, fingerprint
from .b32_model import B32Error, ReferenceUse, SemanticReference
from .drafts import Draft, DraftError, DraftService, Reference
from .metric_drafts import MetricBase, MetricQuery
from .workbench_input import Body, Input, Link, Paragraphs, Publish

KINDS = {"B31_EXPERIENCE": "B3.1", "B33_JUDGMENT": "B3.3", "B34_DECISION": "B3.4", "B35_ACTION": "B3.5"}
Kind = Literal["B31_EXPERIENCE", "B33_JUDGMENT", "B34_DECISION", "B35_ACTION"]
POSITIONS = {key: tuple(k for k in DEFINITIONS[value].model_fields
                        if k in DEFINITIONS[value].content_fields() - {"definition"})
             for key, value in KINDS.items()}


def allowed(position, source):
    if position == "sources":
        return source == "B3"
    if source in ("B1", "METRIC"):
        return True
    if position == "background":
        return False
    if source == "RULE":
        return True
    return source == "B3" and position not in ("questions", "objectives", "applicability", "constraints",
                                               "limitations", "scenarios", "situations")


class Content(Input):
    sections: dict[Token, Paragraphs] = Field(default_factory=dict)
    aliases: list[Name] = Field(default_factory=list, max_length=12)
    definition: str = Field(default="", max_length=2000)
    summary: str = Field(default="", max_length=2000)

    def anchors(self):
        return [(s.ref_id, field, i, j) for field, paragraphs in self.sections.items()
                for i, p in enumerate(paragraphs) for j, s in enumerate(p.segments) if isinstance(s, Link)]

    def missing(self, kind):
        paths = ["content.sections." + k for k in POSITIONS[kind] if not Body._complete(self.sections.get(k))]
        return tuple(paths if self.definition.strip() else ["content.definition", *paths])


class Use(ReferenceUse):
    ref_id: Token
    mode: Literal["EXACT"] = "EXACT"
    selection: Literal["EXPLICIT"] = "EXPLICIT"
    usage: Literal["KNOWLEDGE", "DETERMINISTIC"] = "KNOWLEDGE"

    @field_validator("basis", mode="before")
    @classmethod
    def basis_arrays(cls, value):
        if isinstance(value, dict):
            return {k: tuple(v) if k in ("inputs", "evidence") and isinstance(v, list) else v
                    for k, v in value.items()}
        return value

    def formal(self):
        return ReferenceUse(**{k: getattr(self, k) for k in ReferenceUse.model_fields})

    def stored(self):
        return Reference(self.ref_id, self.position, self.model_dump_json(exclude_none=True),
                         purpose=self.purpose, necessity=self.necessity)


class Hidden(Input):
    ref_id: Token
    position: Token
    redacted: Literal[True]

    @model_validator(mode="before")
    @classmethod
    def boolean_only(cls, value):
        if not isinstance(value, dict) or value.get("redacted") is not True:
            raise ValueError
        return value

    def stored(self):
        return Reference(self.ref_id, self.position, None, True)


class Form(Input):
    kind: Kind
    name: Name
    domain: Token
    content: Content = Field(default_factory=Content)
    references: list[Use | Hidden] = Field(default_factory=list, max_length=32)

    def validate_positions(self):
        anchors = [(i, k) for i, k, *_ in self.content.anchors()]
        refs = [(r.ref_id, r.position) for r in self.references]
        if (self.content.sections.keys() - set(POSITIONS[self.kind])
                or len({i for i, _ in refs}) != len(refs)
                or sorted(anchors) != sorted(pair for pair in refs if pair[1] != "asset")):
            raise DraftError("UNRESOLVED_REFERENCE")
        for use in self.references:
            if isinstance(use, Hidden):
                continue
            t = use.target
            if (not allowed(use.position, t.kind if t.source == "B2" else t.source)
                    or t.source == "B1" and not t.iri
                    or use.usage == "DETERMINISTIC" and t.source != "B2"
                    or (use.necessity == "CONDITIONAL") != bool(use.condition)):
                raise DraftError("UNRESOLVED_REFERENCE")

    def compile(self):
        self.validate_positions()
        if self.content.missing(self.kind) or any(isinstance(r, Hidden) for r in self.references):
            raise DraftError("INCOMPLETE_DEFINITION")
        # Stable local markers preserve inline order without embedding target labels or physical identifiers.
        fields = {}
        for field, paragraphs in self.content.sections.items():
            values = []
            for paragraph in paragraphs:
                if any(not isinstance(s, Link) and ("⟦" in s.text or "⟧" in s.text) for s in paragraph.segments):
                    raise DraftError("UNRESOLVED_REFERENCE")
                values.append("".join("⟦" + s.ref_id + "⟧" if isinstance(s, Link) else s.text
                                      for s in paragraph.segments))
            fields[field] = tuple(values)
        kind = KINDS[self.kind]
        try:
            row = DEFINITIONS[kind](name=self.name, domain=self.domain, definition=self.content.definition,
                                    summary=self.content.summary.strip() or self.content.definition.strip(),
                                    aliases=tuple(self.content.aliases), references=tuple(dict.fromkeys(
                                        r.formal() for r in self.references)), **fields)
            fingerprint(kind, row)
            return row
        except (ValueError, B32Error):
            raise DraftError("INCOMPLETE_DEFINITION") from None


class Save(Form):
    draft_id: Token | None = None
    expected_draft_revision: Revision | None = None
    base: MetricBase | None = None
    removed_ref_ids: list[Token] = Field(default_factory=list, max_length=32)

    @model_validator(mode="after")
    def selector(self):
        if bool(self.draft_id) != bool(self.expected_draft_revision) or self.draft_id and self.base:
            raise ValueError
        return self


class Query(MetricQuery):
    kind: Kind


class Dependencies(Query):
    position: Token
    source: Literal["METRIC", "RULE", "B3"]
    category: Kind | Literal["B32_METHOD"] | None = None


class Semantic(Input):
    kind: Kind
    position: Token
    selection: Candidates


class Release(Publish):
    kind: Kind


def content(doc):
    if doc.kind not in KINDS:
        raise DraftError("ASSET_UNAVAILABLE")
    try:
        return Content.model_validate_json(doc.content)
    except ValueError:
        if doc.kind != "B31_EXPERIENCE":
            raise DraftError("INVALID_REQUEST") from None
        body = Body.model_validate_json(doc.content)
        return Content(definition=body.definition, aliases=body.aliases, summary=body.summary,
                       sections={k: getattr(body, k) for k in POSITIONS[doc.kind]})


def unpack(ref):
    if ref.redacted:
        return Hidden(ref_id=ref.ref_id, position=ref.position, redacted=True)
    try:
        result = Use.model_validate_json(ref.target)
    except ValueError:
        result = Use(ref_id=ref.ref_id, position=ref.position, purpose=ref.purpose, necessity=ref.necessity,
                     target=SemanticReference.model_validate_json(ref.target))
    if (ref.ref_id, ref.position) != (result.ref_id, result.position):
        raise DraftError("UNRESOLVED_REFERENCE")
    return result


def form_of(doc):
    return Form(name=doc.name, domain=doc.domain, kind=doc.kind, content=content(doc),
                references=[unpack(r) for r in doc.references])


class KnowledgeDrafts(DraftService):
    _mode = CallMode.DELEGATED
    previous_content = staticmethod(content)

    def accepts(self, doc):
        return doc.kind in KINDS

    def _visible(self, evidence, tenant, ref, domain):
        if not self.authorized_target(evidence, tenant, ref):
            return False
        try:
            self._reference_check(evidence, domain, ref)
            return True
        except AuthorizationDenied:
            return False

    def authorized_target(self, evidence, tenant, ref):
        try:
            use = unpack(ref)
            for item in (use, use.criterion()):
                if item:
                    target = item.target.model_dump_json(exclude_none=True)
                    self._allow(evidence, "reference", tenant, f"target/{target}", f"position/{ref.position}")
            return True
        except AuthorizationDenied:
            return False

    def formal_access(self, evidence, asset_id, revision):
        tenant, _ = self.actor(evidence)
        self._allow(evidence, "formal.read", tenant, f"asset/{asset_id}", f"version/{revision}")

    def original(self, evidence, base):
        return self._formal(evidence, base.asset_id, str(base.revision))

    def actions(self, evidence, doc):
        return self._draft_actions(evidence, doc.tenant, doc.id)

    def can_edit(self, evidence, doc):
        try:
            self._allow(evidence, "revise", doc.tenant, f"domain/{doc.domain}", f"kind/{doc.kind}",
                        f"asset/{doc.asset_id}")
            return True
        except AuthorizationDenied:
            return False

    def write(self, evidence, data, key, rid, original=None):
        data.validate_positions()
        refs = tuple(r.stored() for r in data.references)
        action = "save" if data.draft_id else "revise" if original else "create"

        def change(previous, tenant, user):
            old = previous or original
            if old and (old.tenant, old.kind, old.domain) != (tenant, data.kind, data.domain):
                raise DraftError("ASSET_UNAVAILABLE")
            existing = {r.ref_id: r for r in old.references} if old else {}
            incoming = {r.ref_id: r for r in refs}
            if set(data.removed_ref_ids) != existing.keys() - incoming.keys():
                raise DraftError("UNRESOLVED_REFERENCE")
            if old:
                anchors = set(data.content.anchors())
                before = set(self.previous_content(old).anchors())
                for uid, ref in existing.items():
                    if uid not in incoming:
                        continue
                    new = incoming[uid]
                    if new.redacted:
                        if {a for a in before if a[0] == uid} != {a for a in anchors if a[0] == uid}:
                            raise DraftError("UNRESOLVED_REFERENCE")
                    elif not self._visible(evidence, tenant, ref, data.domain):
                        raise DraftError("UNRESOLVED_REFERENCE")
                    elif ref.position == "asset" and ref.necessity == "REQUIRED":
                        # A changed inline mention must not silently replace the asset-wide gate.
                        if (new.position != "asset" or new.necessity != "REQUIRED"
                                or unpack(new).target != unpack(ref).target):
                            raise DraftError("UNRESOLVED_REFERENCE")
            resolved = self._references(evidence, tenant, refs, old.references if old else (), domain=data.domain)
            if previous:
                doc = previous
            else:
                uid = uuid4().hex
                doc = Draft(uid, tenant, original.owner if original else user, user, data.name, data.domain,
                            data.kind, "", (), object_id=original.object_id if original else uid)
                if original:
                    doc = replace(doc, asset_id=data.base.asset_id, base_revision=data.base.lifecycle_revision,
                                  base_version=str(data.base.revision), base_digest=data.base.digest)
            return replace(doc, name=data.name, editor=user, content=data.content.model_dump_json(exclude_none=True),
                           references=resolved, revision=previous.revision + 1 if previous else 1)

        body = (data.name, data.domain, data.kind, data.base.asset_id if original else None,
                data.model_dump_json(exclude_none=True))
        return self._write(evidence, action, data.draft_id, data.expected_draft_revision, key, body, change,
                           client_id=rid, kind=data.kind, domain=data.domain)
