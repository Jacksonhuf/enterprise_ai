"""Append the approved authoring projection and B3 snapshot in one B-owned transaction."""

from datetime import datetime, UTC
from hashlib import sha256
import json

from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode

from .b3_model import B3Error, fingerprint, snapshot
from .b32_service import professional_scope
from .drafts import DraftError
from .knowledge_drafts import KINDS, Form


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


class Reviews:
    kinds = KINDS
    form_type = Form
    action, resource, domain_prefix = "b3.review", "b3.knowledge", "b3"

    def __init__(self, repository, identities, access, approval, previous):
        self.repository, self.identities, self.access = repository, identities, access
        self.approval, self.previous = approval, previous

    @classmethod
    def verified(cls, row, record):
        rev, version_digest, key, number, raw, checksum = record
        try:
            event = json.loads(raw)
            form = cls.form_type.model_validate_json(json.dumps(event["form"]))
            kind = getattr(row, "kind", "B3.2")
            if (rev != row.revision or version_digest != row.digest or digest(event) != checksum
                    or event["version"] != [kind, row.object_id, rev, row.digest]
                    or event["draft"] != [key, number] or event["decision"] != "APPROVED"
                    or cls.kinds[form.kind] != kind or form.compile() != row.definition
                    or not event["user"] or not event["client"]):
                raise ValueError
        except (KeyError, ValueError, TypeError, DraftError):
            raise B3Error("STORAGE_ERROR") from None
        return form

    def read(self, evidence, reference):
        with self.repository.for_kind(reference.kind).transaction(readonly=True) as store:
            record = store.review(reference.object_id, reference.revision)
            if record:
                row = store.get(reference.object_id, reference.revision)
                if not row or row.digest != reference.digest:
                    raise AuthorizationDenied()
                self.verified(row, record)
                return self.approval(reference, 1, record[-1])
        return self.previous.read(evidence, reference)

    def managed(self, row):
        with self.repository.for_kind(getattr(row, "kind", "B3.2")).transaction(readonly=True) as store:
            return bool(store.review(row.object_id, row.revision))

    def has_submission(self, doc):
        with self.repository.for_kind(self.kinds[doc.kind]).transaction(readonly=True) as store:
            return bool(store.review(doc.object_id, draft=(digest([doc.tenant, doc.id]), doc.revision)))

    def stage(self, evidence, service, doc, form, definition):
        kind, uid = self.kinds[doc.kind], doc.object_id
        key = digest([doc.tenant, doc.id])
        context = self.identities.authenticate(evidence)
        if not context or context.mode != CallMode.DELEGATED:
            raise AuthorizationDenied()
        version_digest = service.authorize_submission(evidence, uid, definition, editing=bool(doc.asset_id))
        with self.repository.for_kind(kind).transaction() as store:
            record = store.review(uid, draft=(key, doc.revision))
            current = store.get(uid)
            if current and current.definition.domain != doc.domain:
                raise AuthorizationDenied()
            if not record and not doc.asset_id and current:
                # A previous reviewed revision may have failed before A6 activation.
                prior = store.review(uid, current.revision)
                if not prior or prior[2] != key:
                    raise DraftError("REVISION_CONFLICT")
            revision = record[0] if record else (current.revision + 1 if current else 1)
            self.access.authorize(evidence, AccessRequest(self.action, self.resource, frozenset((
                "tenant/" + doc.tenant, self.domain_prefix + "/domain/" + doc.domain, professional_scope(kind, uid, revision),
                "digest/" + version_digest, "draft/" + doc.id))))
            if record:
                row = store.get(uid, revision)
                if not row or self.verified(row, record) != form or row.digest != version_digest:
                    raise DraftError("REVISION_CONFLICT")
                return row
            row = snapshot(kind, uid, revision, version_digest, definition)
            event = dict(version=[kind, uid, revision, fingerprint(kind, definition)], draft=[key, doc.revision],
                         base=[doc.asset_id, doc.base_revision, doc.base_version, doc.base_digest],
                         form=form.model_dump(mode="json", exclude_none=True), decision="APPROVED",
                         editor=digest(doc.editor), user=digest(context.user.subject), client=digest(context.client.subject),
                         client_kind=context.client.kind.value, reviewed_at=datetime.now(UTC).isoformat())
            store.append(row)
            store.append_review(row, key, doc.revision, json.dumps(event, ensure_ascii=False), digest(event))
            return row
