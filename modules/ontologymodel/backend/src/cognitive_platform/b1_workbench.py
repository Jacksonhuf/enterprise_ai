"""B1 authoring and lifecycle composition. Mapping has its own release process."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from .domains.a_assets.workbench import Candidate, IncompleteDefinition, Workbench
from .domains.b_cognition.b1_drafts import KIND, ModelDrafts
from .domains.b_cognition.b1_model import Model, Version
from .domains.b_cognition.draft_mysql import MySQLRepository
from .domains.b_cognition.drafts import DraftError, Reference
from .domains.b_cognition.workbench_input import ModelContent
from .shared.errors import AuthorizationDenied


def _ref(model):
    return ProfessionalRef(AssetKind.B1_MODEL, model.model, model.domain)


def _issues(paths):
    return [dict(path=p, code="REQUIRED_FOR_ACTIVATION", message="请关联已导入的模型包。") for p in paths]


@dataclass(frozen=True, repr=False)
class ModelWorkbenchDependencies:
    connect: Callable
    tenant_for: Callable[[object], str]
    owner_display: Callable[[object, str], str]
    audit: Callable[[dict], None]


class ModelWorkbench:
    def __init__(self, deps, assets, lifecycle, b1, **providers):
        if not isinstance(deps, ModelWorkbenchDependencies) or not all(
                callable(p) for p in (deps.connect, deps.tenant_for, deps.owner_display, deps.audit)):
            raise ValueError("Invalid B1 workbench dependencies")
        self._assets = assets
        self._lifecycle = lifecycle
        self._b1 = b1
        self._owner = deps.owner_display
        self._wb = Workbench(assets, lifecycle, self, tenant_for=deps.tenant_for,
                             draft_repository=MySQLRepository(deps.connect),
                             draft_service=ModelDrafts, **providers)
        self._drafts = self._wb.drafts
        self.actor = self._drafts.actor
        self.audit = deps.audit

    def _package(self, evidence, doc):
        if doc.issues:
            raise IncompleteDefinition(doc.issues)
        body = ModelContent.model_validate_json(doc.content)
        version = Version(Model(doc.domain, doc.object_id), body.version)
        package = self._b1.version_summary(evidence, version)
        if body.model != doc.object_id or package["digest"] != body.digest:
            raise DraftError("VERSION_CONFLICT")
        return version, package

    def prepare(self, evidence, draft):
        version, package = self._package(evidence, draft)
        if (package["review_outcome"] != "APPROVED"
                and not self._assets.find_by_professional_ref(evidence, _ref(version.model))):
            raise DraftError("B1_APPROVAL_REQUIRED")
        if self._b1.verify_package(evidence, version) != package["digest"]:
            raise DraftError("VERSION_CONFLICT")
        return Candidate(ProfessionalVersion(_ref(version.model), version.version), package["digest"], False)

    def _states(self, evidence, model):
        asset_id = self._assets.find_by_professional_ref(evidence, _ref(model))
        if not asset_id:
            return None, None, {}
        latest = self._lifecycle.get_lifecycle(evidence, asset_id)
        states = {}
        if latest:
            # Do not infer prior use from names or version ordering.
            revision = 0
            while revision < latest.revision:
                page = self._lifecycle.history(evidence, asset_id, after_revision=revision,
                                               limit=min(100, latest.revision - revision))
                if not page:
                    raise DraftError("STATUS_UNAVAILABLE")
                for event in page:
                    version = event.version
                    if (event.revision != revision + 1 or version.asset_id != asset_id
                            or version.key.ref != _ref(model)):
                        raise DraftError("STATUS_UNAVAILABLE")
                    revision = event.revision
                    states[version.key.version] = (version.digest, "INACTIVE")
            if (event != latest or latest.status not in (LifecycleStatus.EFFECTIVE, LifecycleStatus.INACTIVE)
                    or self._lifecycle.get_lifecycle(evidence, asset_id) != latest):
                raise DraftError("STATUS_UNAVAILABLE")
            if latest.status == LifecycleStatus.EFFECTIVE:
                states[latest.version.key.version] = (latest.version.digest, "EFFECTIVE")
        return asset_id, latest, states

    def save(self, evidence, data, *, key, rid, **_):
        def bind(doc, content, previous):
            if not content.model or (previous and not data.model and previous.name == doc.name):
                return doc
            model = Model(doc.domain, content.model)
            if content.version:
                self._package(evidence, doc)
                if self._b1.catalog(evidence, (model,)) != [{"key": model, "label": doc.name}]:
                    raise DraftError("MODEL_CONFLICT")
            asset_id, latest, states = self._states(evidence, model)
            if content.version in states:
                raise DraftError("VERSION_CONFLICT")
            if previous and previous.asset_id:
                if previous.asset_id != asset_id:
                    raise DraftError("REVISION_CONFLICT")
                return doc
            if not data.asset_id:
                if asset_id:
                    if latest or not previous:
                        raise DraftError("REVISION_CONFLICT")
                    # A previous activation attempt may already have committed A1.
                    owner = self._assets.get_asset(evidence, asset_id).responsibility.owner
                    if owner.kind != "USER" or owner.subject != doc.owner:
                        raise DraftError("REVISION_CONFLICT")
                    return replace(doc, asset_id=asset_id)
                return doc
            if asset_id != data.asset_id or data.expected_lifecycle_revision != (latest.revision if latest else 0):
                raise DraftError("REVISION_CONFLICT")
            asset = self._assets.get_asset(evidence, asset_id)
            return replace(doc, asset_id=asset_id, owner=asset.responsibility.owner.subject,
                           base_revision=data.expected_lifecycle_revision,
                           base_version=latest.version.key.version if latest else None,
                           base_digest=latest.version.digest if latest else None)

        result = self._drafts.save_model(evidence, data, bind, key=key, rid=rid)
        return dict(draft_id=result.id, draft_revision=result.revision, display_status="PENDING",
                    allowed_actions=result.allowed_actions, issues=_issues(result.issues),
                    request_id=result.client_request_id)

    def drafts(self, evidence, data, **_):
        rows = self._drafts.versions(evidence, domain=data.domain, kind=KIND)
        return dict(can_create=self._drafts.can_create(evidence, data.domain, KIND),
                    items=[dict(draft_id=doc.id, draft_revision=doc.revision, name=doc.name,
                                asset_id=doc.asset_id, allowed_actions=actions, display_status="PENDING")
                           for doc, published, actions in rows if published is None])

    def read(self, evidence, data, **_):
        doc = self._drafts.read(evidence, data.draft_id, kind=KIND)
        body = ModelContent.model_validate_json(doc.content)
        fields = body.model_dump(exclude_none=True)
        if body.version:
            try:
                self._package(evidence, doc)
            except AuthorizationDenied:
                fields = dict(description=body.description, package_redacted=True)
        return dict(**fields, draft_id=doc.id, draft_revision=doc.revision, kind=KIND, domain=doc.domain,
                    allowed_actions=self._drafts.actions(evidence, doc),
                    name=doc.name, asset_id=doc.asset_id, base_revision=doc.base_revision,
                    owner_display=self._owner(evidence, doc.owner), display_status="PENDING", issues=_issues(doc.issues))

    def browse(self, evidence, data, **_):
        return self._b1.browse_model(evidence, data)

    def references(self, evidence, data, *, drafts=None, **_):
        def effective(selectors):
            revisions = []
            for sel in selectors:
                ref = _ref(sel.key().model)
                asset_id = self._assets.find_by_professional_ref(evidence, ref)
                latest = self._lifecycle.get_lifecycle(evidence, asset_id) if asset_id else None
                if (not latest or latest.status != LifecycleStatus.EFFECTIVE
                        or latest.version.asset_id != asset_id or latest.version.digest != sel.digest
                        or latest.version.key != ProfessionalVersion(ref, sel.version)):
                    raise DraftError("VERSION_CONFLICT")
                revisions.append((asset_id, latest.revision))
            return revisions

        def visible(target):
            ref = Reference("candidate", data.position, target.model_dump_json())
            return (drafts or self._drafts).reference_visible(evidence, data.domain, ref)

        return self._b1.references(evidence, data, visible=visible, effective=effective)

    def versions(self, evidence, data, **_):
        model = Model(data.domain, data.model)
        page = self._b1.list_versions(evidence, model, after=data.after)
        asset_id, latest, states = self._states(evidence, model)
        items = []
        for version in page["versions"]:
            try:
                package = self._b1.version_summary(evidence, Version(model, version))
            except AuthorizationDenied:
                continue
            digest, status = states.get(version, (package["digest"], "PENDING"))
            if digest != package["digest"]:
                raise DraftError("STATUS_UNAVAILABLE")
            item = dict(package, version=version, display_status=status)
            if status != "PENDING":
                try:
                    doc, _ = self._drafts.formal_document(evidence, asset_id, version, kind=KIND)
                except (DraftError, AuthorizationDenied) as error:
                    if isinstance(error, DraftError) and error.code != "ASSET_UNAVAILABLE":
                        raise
                else:
                    item["description"] = ModelContent.model_validate_json(doc.content).description
            items.append(item)
        owner = self._assets.get_asset(evidence, asset_id).responsibility.owner if asset_id else None
        return dict(name=page["name"], asset_id=asset_id, lifecycle_revision=latest.revision if latest else 0,
                    owner_display=self._owner(evidence, owner.subject) if owner else None,
                    items=items, next_after=page["next_after"])

    def review(self, evidence, data, *, rid, **_):
        def record(doc):
            version, package = self._package(evidence, doc)
            if package["digest"] != data.digest:
                raise DraftError("VERSION_CONFLICT")
            _, latest, states = self._states(evidence, version.model)
            if version.version in states or (latest.revision if latest else 0) != doc.base_revision:
                raise DraftError("REVISION_CONFLICT")
            result = self._b1.record_review(evidence, version, data.outcome, expected_digest=data.digest,
                                            expected_revision=data.expected_review_revision)
            return dict(draft_id=doc.id, domain=doc.domain, model=doc.object_id, version=version.version,
                        digest=data.digest, review_revision=result["revision"], outcome=result["outcome"],
                        reviewed_at=result["reviewed_at"], request_id=rid)

        return self._drafts.review_model(evidence, data, record)

    def publish(self, evidence, data, *, key, **_):
        result = self._wb.publish(evidence, data.draft_id, data.expected_draft_revision, key=key, kind=KIND)
        selector = dict(asset_id=result.asset_id, domain=result.domain, model=result.object_id,
                        version=result.version, digest=result.digest)
        return dict(request_id=result.request_id, lifecycle_revision=result.lifecycle_revision,
                    display_status=result.display_status, selector=selector)
