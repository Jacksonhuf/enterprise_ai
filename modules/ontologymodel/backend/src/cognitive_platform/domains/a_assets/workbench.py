"""Internal management view and publication. A6 remains the authority for current use."""

from dataclasses import dataclass
from datetime import UTC, datetime
import re
from typing import Protocol

from cognitive_platform.domains.b_cognition.drafts import Draft, DraftError, DraftService, Published
from cognitive_platform.shared.errors import AuthorizationDenied

from .a123_model import AssetError, Responsibility, SubjectRef
from .a6_model import LifecycleStatus, ProfessionalVersion


@dataclass(frozen=True)
class Candidate:
    key: ProfessionalVersion
    digest: str
    executable: bool
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True)
class BindingProof:
    candidate: Candidate
    implementation_version: str
    dependencies: tuple[str, ...]
    expires_at: datetime


class IncompleteDefinition(AssetError):
    def __init__(self, paths):
        super().__init__("INCOMPLETE_DEFINITION")
        self.paths = paths


class Professional(Protocol):
    def prepare(self, evidence: object, draft: Draft) -> Candidate:
        """Validate and materialize once per tenant, draft and revision."""
        ...

    def binding(self, evidence: object, candidate: Candidate) -> BindingProof | None:
        """Recheck current trusted binding, exact version, capability and dependencies."""
        ...


@dataclass(frozen=True)
class Row:
    name: str
    domain: str
    kind: str
    display_status: str
    asset_id: str | None
    version: str | None
    digest: str | None
    draft_id: str | None
    draft_revision: int | None
    allowed_actions: tuple[str, ...]
    object_id: str | None = None


@dataclass(frozen=True)
class Page:
    items: tuple[Row, ...]
    total: int


class Workbench:
    def __init__(self, assets, lifecycle, professional: Professional, *, tenant_for, identity_provider,
                 policy_provider, draft_repository=None, reference_check=None, draft_service=DraftService):
        self.drafts = draft_service(tenant_for=tenant_for, identity_provider=identity_provider,
                                   policy_provider=policy_provider, activate=self._activate,
                                   repository=draft_repository, reference_check=reference_check)
        self._assets = assets
        self._lifecycle = lifecycle
        self._professional = professional

    def revise(self, evidence, asset_id, version, *, key, client_id=None, edit=None):
        def current_revision():
            current = self._lifecycle.get_lifecycle(evidence, asset_id)
            if current is None or current.version.asset_id != asset_id:
                raise AssetError("STATUS_UNAVAILABLE")
            return current.revision

        return self.drafts.copy_version(evidence, asset_id, version, current_revision, key=key,
                                        client_id=client_id, edit=edit)

    def publish(self, evidence, draft_id, expected, *, key, kind=None):
        return self.drafts.publish(evidence, draft_id, expected, key=key, kind=kind)

    def _activate(self, evidence, doc, request_id, recheck, *, recovering):
        if issues := doc.issues:
            raise IncompleteDefinition(issues)
        candidate = self._professional.prepare(evidence, doc)
        ref = candidate.key.ref
        if (ref.object_id != doc.object_id or ref.kind.name != doc.kind
                or not isinstance(candidate.key.version, str)
                or (doc.kind == "B31_EXPERIENCE" and not re.fullmatch("[1-9][0-9]{0,18}", candidate.key.version))
                or type(candidate.executable) is not bool or not candidate.key.version
                or (doc.kind in ("B2_METRIC", "B2_RULE") and not candidate.executable)
                or not isinstance(candidate.digest, str) or not re.fullmatch("[a-f0-9]{64}", candidate.digest)):
            raise AssetError("INVALID_BINDING")
        asset_id = doc.asset_id or self._assets.register_asset(
            evidence, ref, responsibility=Responsibility(SubjectRef("USER", doc.owner)),
        )
        current = self._lifecycle.get_lifecycle(evidence, asset_id)
        if recovering and current and current.revision > doc.base_revision + 1:
            # The acknowledgement may have been lost before a later stop or supersession.
            history = self._lifecycle.history(evidence, asset_id, after_revision=doc.base_revision, limit=1)
            if not history or history[0].request_id != request_id:
                raise DraftError("REVISION_CONFLICT")
            event = history[0]
        elif current and current.request_id == request_id:
            event = current
        else:
            if (current.revision if current else 0) != doc.base_revision:
                raise DraftError("REVISION_CONFLICT")
            if recovering:
                # A6 is still at the original revision. A definite rejection can release the draft.
                recheck()
            if candidate.executable:
                proof = self._professional.binding(evidence, candidate)
                if (not isinstance(proof, BindingProof) or proof.candidate != candidate
                        or not isinstance(proof.implementation_version, str) or not proof.implementation_version.strip()
                        or proof.dependencies != candidate.dependencies or not isinstance(proof.expires_at, datetime)
                        or proof.expires_at.tzinfo is None or proof.expires_at <= datetime.now(UTC)):
                    raise AssetError("BINDING_REQUIRED")
            recheck()
            event = self._lifecycle.activate(
                evidence, asset_id, candidate.key, expected_revision=doc.base_revision,
                reason="Publish professional version", request_id=request_id,
                expected_digest=candidate.digest,
            )
        if (event.request_id != request_id or event.revision != doc.base_revision + 1
                or event.status != LifecycleStatus.EFFECTIVE or event.version.key != candidate.key
                or event.version.digest != candidate.digest or event.version.asset_id != asset_id):
            raise AssetError("STATUS_UNAVAILABLE")
        return Published(doc.id, asset_id, candidate.key.version, candidate.digest, event.revision, request_id,
                         object_id=doc.object_id, domain=doc.domain if doc.kind == "B1_MODEL" else None)

    def search(self, evidence, *, domain=None, kind=None, query="", status=None, offset=0, limit=20):
        if (type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100
                or status not in (None, "PENDING", "EFFECTIVE", "INACTIVE")):
            raise AssetError("INVALID_INPUT")
        rows = self.catalog(evidence, domain=domain, kind=kind, query=query, status=status)
        return Page(rows[offset:offset + limit], len(rows))

    def catalog(self, evidence, *, domain=None, kind=None, query="", status=None, draft_id=None, asset_id=None):
        rows = []
        current = {}
        for doc, published, actions in self.drafts.versions(
                evidence, domain=domain, kind=kind, draft_id=draft_id, asset_id=asset_id):
            if query.casefold() not in doc.name.casefold():
                continue
            if published is None:
                row = Row(doc.name, doc.domain, doc.kind, "PENDING", doc.asset_id,
                          None, None, doc.id, doc.revision, actions)
            else:
                asset_id = published.asset_id
                if asset_id not in current:
                    try:
                        current[asset_id] = self._lifecycle.get_lifecycle(evidence, asset_id)
                    except AuthorizationDenied:
                        continue
                event = current[asset_id]
                if (event is None or event.version.asset_id != asset_id
                        or event.version.key.ref.object_id != doc.object_id or event.version.key.ref.kind.name != doc.kind
                        or event.status not in (LifecycleStatus.INACTIVE, LifecycleStatus.EFFECTIVE)
                        or event.revision < published.lifecycle_revision):
                    raise AssetError("STATUS_UNAVAILABLE")
                active = (event.status == LifecycleStatus.EFFECTIVE
                          and event.version.lifecycle_revision == published.lifecycle_revision)
                if active and (event.version.digest != published.digest
                               or event.version.key.version != published.version):
                    raise AssetError("STATUS_UNAVAILABLE")
                row = Row(doc.name, doc.domain, doc.kind, "EFFECTIVE" if active else "INACTIVE",
                          asset_id, published.version, published.digest, None, None, actions, doc.object_id)
            if not status or row.display_status == status:
                rows.append(row)
        return tuple(rows)
