"""B1 editing metadata. The immutable TTL bytes stay in the professional package store."""

from dataclasses import replace
from typing import Literal
from uuid import uuid4

from pydantic import Field, model_validator

from .b1_model import token
from .b2_model import Digest, Name, Revision, Token
from .drafts import Draft, DraftError, DraftService
from .workbench_input import Input, ModelContent, Publish


KIND = "B1_MODEL"


class Domain(Input):
    domain: Token


class Versions(Domain):
    model: Token
    after: Token = ""


class ModelSave(ModelContent, Domain):
    kind: Literal["B1_MODEL"]
    name: Name
    draft_id: Token | None = None
    expected_draft_revision: Revision | None = None
    asset_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    expected_lifecycle_revision: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def selectors(self):
        if (self.draft_id is None) != (self.expected_draft_revision is None):
            raise ValueError("Incomplete draft selector")
        if (self.asset_id is None) != (self.expected_lifecycle_revision is None):
            raise ValueError("Incomplete lifecycle selector")
        if self.asset_id and (self.draft_id or not self.model):
            raise ValueError("Specify base only when starting an edit")
        if not all(token(v) for v in (self.domain, self.model, self.version) if v):
            raise ValueError("Invalid package selector")
        return self


class Review(Publish):
    digest: Digest
    expected_review_revision: int = Field(ge=0)
    outcome: Literal["APPROVED", "REJECTED", "CHANGES_REQUESTED"]


class ModelDrafts(DraftService):
    def actions(self, evidence, doc):
        return self._draft_actions(evidence, doc.tenant, doc.id)

    def save_model(self, evidence, data, bind, *, key, rid):
        action = "save" if data.draft_id else "revise" if data.asset_id else "create"
        body = (data.name, data.domain, KIND, data.asset_id, data.model_dump())

        def apply(previous, tenant, user):
            doc = previous or Draft(uuid4().hex, tenant, user, user, data.name, data.domain, KIND, "", ())
            content = ModelContent.model_validate(data.model_dump(include=set(ModelContent.model_fields),
                                                                 exclude_none=True))
            if previous:
                old = ModelContent.model_validate_json(previous.content)
                if old.model and not content.model:
                    # Metadata-only edits retain the stored selector, even for a restricted collaborator.
                    content = old.model_copy(update={"description": content.description})
                if (old.model and old.model != content.model) or (old.version and not content.version):
                    raise DraftError("INVALID_REQUEST")
            doc = replace(doc, name=data.name, editor=user, revision=previous.revision + 1 if previous else 1,
                          content=content.model_dump_json(exclude_none=True), object_id=content.model or doc.id)
            return bind(doc, content, previous)

        return self._write(evidence, action, data.draft_id, data.expected_draft_revision, key, body, apply,
                           client_id=rid, kind=KIND, domain=data.domain)

    def review_model(self, evidence, data, record):
        tenant, _ = self.actor(evidence)
        with self._repository.transaction() as store:
            entry = self._get(store, tenant, data.draft_id)
            if entry.doc.kind != KIND or entry.published:
                raise DraftError("ASSET_UNAVAILABLE")
            self._allow(evidence, "read", tenant, f"draft/{data.draft_id}")
            if entry.pending:
                raise DraftError("COMMIT_UNKNOWN")
            if entry.doc.revision != data.expected_draft_revision:
                raise DraftError("REVISION_CONFLICT")
            return record(entry.doc)
