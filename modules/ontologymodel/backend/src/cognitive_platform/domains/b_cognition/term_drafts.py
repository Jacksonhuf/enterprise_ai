"""B2.1 editing forms. The workbench stores references separately from editable text."""

from dataclasses import replace
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, field_validator, model_validator

from cognitive_platform.shared.errors import AuthorizationDenied

from .b1_model import token
from .b2_model import B1Reference, B2Reference, Definition, Digest, Name, Revision, Token
from .drafts import Draft, DraftError, DraftService, Reference
from .workbench_input import Input, Publish, TermContent


KIND = "B2_TERM"


class TermIssue(DraftError):
    def __init__(self, path, code):
        super().__init__("INVALID_REQUEST")
        self.path, self.reason = path, code


class TermBase(Input):
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: Revision
    digest: Digest
    lifecycle_revision: Revision


class TermQuery(Input):
    domain: Token
    query: str = Field(default="", max_length=160)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


def validate_words(name, aliases, definition=""):
    seen = {name.casefold()}
    for path, value in (("name", name), ("definition", definition)):
        try:
            Definition.plain_text(value)
        except ValueError:
            raise TermIssue(path, "INVALID_TEXT") from None
    for i, alias in enumerate(aliases):
        try:
            Definition.plain_text(alias)
        except ValueError:
            raise TermIssue(f"aliases.{i}", "INVALID_TEXT") from None
        if alias.casefold() in seen:
            raise TermIssue(f"aliases.{i}", "DUPLICATE_ALIAS")
        seen.add(alias.casefold())


class ObjectName(Input):
    kind: Literal["OBJECT"]


class PropertyName(Input):
    kind: Literal["PROPERTY"]
    target: B1Reference


class MetricName(Input):
    kind: Literal["METRIC"]
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    target: B2Reference


class NameQuery(TermQuery):
    subject: B1Reference


class TermPublish(Publish):
    confirmation: Digest | None = None


class TermHistory(Input):
    asset_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    after_revision: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class TermCheck(Input):
    kind: Literal["B2_TERM"]
    domain: Token
    subject: B1Reference
    name_source: Annotated[ObjectName | PropertyName | MetricName, Field(discriminator="kind")]
    aliases: list[Name] | None = Field(default=None, max_length=32)
    draft_id: Token | None = None
    base: TermBase | None = None

    @model_validator(mode="after")
    def scope(self):
        if not token(self.domain) or self.base and self.draft_id:
            raise ValueError("Invalid term scope")
        if self.subject.kind != "CLASS":
            raise TermIssue("subject", "INVALID_SUBJECT")
        return self


class TermSave(TermCheck):
    expected_draft_revision: Revision | None = None
    definition: str | None = Field(default=None, max_length=2000)

    @field_validator("definition")
    @classmethod
    def trim(cls, value):
        return value.strip()

    @model_validator(mode="after")
    def selectors(self):
        if (self.draft_id is None) != (self.expected_draft_revision is None):
            raise ValueError("Missing draft revision")
        return self


class TermDrafts(DraftService):
    def actions(self, evidence, doc):
        return self._draft_actions(evidence, doc.tenant, doc.id)

    def formal_access(self, evidence, base):
        tenant, _ = self.actor(evidence)
        self._allow(evidence, "formal.read", tenant, f"asset/{base.asset_id}", f"version/{base.revision}")

    def formal_actions(self, evidence, doc):
        try:
            self._allow(evidence, "revise", doc.tenant, f"domain/{doc.domain}", f"kind/{KIND}", f"asset/{doc.asset_id}")
        except AuthorizationDenied:
            return ("read",)
        with self._repository.transaction(readonly=True) as store:
            if any(not e.published and e.doc.asset_id == doc.asset_id for e in store.entries(doc.tenant)):
                return ("read",)
        return ("read", "revise")

    def save_term(self, evidence, data, formal, name, *, key, rid):
        action = "save" if data.draft_id else "revise" if data.base else "create"
        asset_id = data.base.asset_id if data.base else None
        body = (name, data.domain, KIND, asset_id, data.model_dump(exclude_none=True))

        def apply(previous, tenant, user):
            if previous:
                doc = previous
            elif data.base:
                doc = formal(evidence, data.base)
                if doc.domain != data.domain:
                    raise DraftError("INVALID_REQUEST")
            else:
                uid = uuid4().hex
                doc = Draft(uid, tenant, user, user, name, data.domain, KIND, "{}", (), object_id=uid)

            content = TermContent.model_validate_json(doc.content)
            if data.definition is not None:
                content.definition = data.definition
            if data.aliases is not None:
                content.aliases = data.aliases
            validate_words(name, content.aliases, content.definition)

            source = data.name_source
            content.source_kind = source.kind
            content.metric_asset_id = getattr(source, "asset_id", None)
            selected = [Reference("subject", "subject", data.subject.model_dump_json())]
            if source.kind != "OBJECT":
                selected.append(Reference("name_source", "name_source", source.target.model_dump_json()))
            refs = self._references(evidence, tenant, tuple(selected), domain=data.domain)
            refs += tuple(r for r in doc.references if r.position == "related"
                          and all(r.target != item.target for item in refs))
            if len(refs) > 24:
                raise TermIssue("subject", "PRESERVED_REFERENCES")
            return replace(doc, name=name, editor=user, references=refs,
                           content=content.model_dump_json(exclude_none=True),
                           revision=previous.revision + 1 if previous else 1)

        return self._write(evidence, action, data.draft_id, data.expected_draft_revision, key, body, apply,
                           client_id=rid, kind=KIND, domain=data.domain)

    def publish_term(self, evidence, data, key):
        return self._write(evidence, "publish", data.draft_id, data.expected_draft_revision, key,
                           (data.confirmation,), kind=KIND)

    def search(self, evidence, data):
        tenant, _ = self.actor(evidence)
        query = data.query.strip().casefold()
        matches = []
        with self._repository.transaction(readonly=True) as store:
            for entry in store.entries(tenant):
                doc = entry.doc
                if entry.published or doc.kind != KIND or doc.domain != data.domain:
                    continue
                actions = self.actions(evidence, doc)
                if "read" not in actions:
                    continue
                if entry.pending:
                    raise DraftError("COMMIT_UNKNOWN")
                content = TermContent.model_validate_json(doc.content)
                redacted = bool(content.source_kind) and any(
                    ref.position != "related" and not self._visible(evidence, tenant, ref, doc.domain)
                    for ref in doc.references)
                if not content.source_kind or redacted:
                    actions = tuple(action for action in actions if action != "publish")
                fields = []
                if not redacted and query in doc.name.casefold():
                    fields.append("name")
                if query and any(query in alias.casefold() for alias in content.aliases):
                    fields.append("aliases")
                if fields or not query:
                    matches.append(dict(name=None if redacted else doc.name, name_source_redacted=redacted,
                                        domain=doc.domain, kind=KIND, draft_id=doc.id,
                                        draft_revision=doc.revision, matched_fields=fields,
                                        definition_excerpt=content.definition[:240], allowed_actions=actions,
                                        display_status="PENDING"))
        matches.sort(key=lambda item: ((item["name"] or "").casefold(), item["draft_id"]))
        return dict(can_create=self.can_create(evidence, data.domain, KIND), total=len(matches),
                    offset=data.offset, limit=data.limit, items=matches[data.offset:data.offset + data.limit])
