"""Opt-in editing API for B3 narratives. No evaluation, workflow or business writes."""

from .domains.a_assets.a123_model import AssetKind, B3_TYPES, ProfessionalRef
from .domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from .domains.a_assets.workbench import Candidate, IncompleteDefinition, Workbench
from .domains.b_cognition.b2_model import B2Reference
from .domains.b_cognition.b32_model import B3Reference, ReferenceUse, SemanticReference
from .domains.b_cognition.draft_mysql import MySQLRepository
from .domains.b_cognition.drafts import DraftError
from .domains.b_cognition.knowledge_drafts import (
    Hidden, KINDS, KnowledgeDrafts, POSITIONS, Use, allowed, form_of, unpack,
)
from .domains.b_cognition.metric_drafts import MetricBase
from .domains.b_cognition.workbench_input import DraftKey
from .shared.errors import AuthorizationDenied, InternalCallError
from .term_sources import TermSources, page
from .workbench_service import issues


REVIEW_POINTS = {
    "B31_EXPERIENCE": ("insights", "核对趋势所需的连续观察，经验不能自动作为硬约束。"),
    "B33_JUDGMENT": ("evidence_basis", "区分事实、推断和结论，证据冲突或不足时保留待核实项。"),
    "B34_DECISION": ("factors", "先核实必需准入条件，再比较方案。未知不能作为许可。"),
    "B35_ACTION": ("constraints", "核对责任岗位、审批与风险，行动建议不触发业务操作。"),
}


def base_of(version):
    return MetricBase(asset_id=version.asset_id, revision=int(version.key.version),
                      digest=version.digest, lifecycle_revision=version.lifecycle_revision)


def position(data, source):
    if (data.position not in (*POSITIONS[data.kind], "asset") or not allowed(data.position, source)):
        raise DraftError("UNRESOLVED_REFERENCE")


class KnowledgeWorkbench:
    kinds = KINDS
    draft_service = KnowledgeDrafts
    form_of = staticmethod(form_of)
    position = staticmethod(position)

    def __init__(self, deps, assets, lifecycle, models, b2, b3, effective, formal, reviews, support,
                 condition_check, **providers):
        self.assets, self.lifecycle, self.models = assets, lifecycle, models
        self.b2, self.b3, self.effective, self.formal = b2, b3, effective, formal
        self.reviews, self.support = reviews, support
        self.condition_check = condition_check
        self.wb = Workbench(assets, lifecycle, self, tenant_for=deps.tenant_for, draft_service=self.draft_service,
                            draft_repository=MySQLRepository(deps.connect), reference_check=self._resolve, **providers)
        self.docs = self.wb.drafts
        self.actor, self.audit, self.owner = self.docs.actor, deps.audit, deps.owner_display

    def _resolve(self, evidence, domain, ref):
        try:
            use = unpack(ref).formal()
            self.formal.resolve(evidence, use)
            if use.basis:
                self.formal.resolve(evidence, use.criterion())
                self.condition_check(evidence, use.basis)
        except (ValueError, InternalCallError):
            raise AuthorizationDenied() from None

    def _visible(self, evidence, data, target):
        use = Use(ref_id="candidate", position=data.position, purpose="candidate", target=target)
        return self.docs.reference_visible(evidence, data.domain, use.stored())

    def candidates(self, evidence, data, **_):
        self.position(data, "B1")
        if data.selection.position != "reference":
            raise DraftError("INVALID_REQUEST")

        tenant, _ = self.actor(evidence)

        class Scope:
            def reference_visible(_, auth, domain, ref):
                target = SemanticReference.model_validate_json(ref.target)
                use = Use(ref_id="candidate", position=data.position, purpose="candidate", target=target)
                # The B1 index service verifies the selected packages before and after browsing.
                return self.docs.authorized_target(auth, tenant, use.stored())

        return self.models.references(evidence, data.selection, drafts=Scope())

    def _current(self, evidence, domain, kind):
        category = B3_TYPES[AssetKind[kind]]
        service = self.b3.for_kind(category)
        after = None
        while True:
            heads, after = service.list(evidence, (domain,), after=after)
            for head in heads:
                try:
                    version = self.effective.resolve(evidence, ProfessionalRef(AssetKind[kind], head.object_id))
                    row = service.exact(evidence, head.object_id, int(version.key.version), version.digest)
                    self.docs.formal_access(evidence, version.asset_id, row.revision)
                except AuthorizationDenied:
                    continue
                if row.definition.domain == domain:
                    yield version, row
            if not after:
                break

    def dependencies(self, evidence, data, **_):
        self.position(data, data.source)
        rows = []
        if data.source == "B3":
            if not data.category:
                raise DraftError("INVALID_REQUEST")
            values = self._current(evidence, data.domain, data.category)
        else:
            if data.category:
                raise DraftError("INVALID_REQUEST")
            values = TermSources(self.effective, None, self.b2).current(evidence, data.source, data.domain)
        for version, row in values:
            if data.query.casefold() not in row.definition.name.casefold():
                continue
            if data.category:
                target = B3Reference(kind=B3_TYPES[AssetKind[data.category]], object_id=row.object_id,
                                     revision=row.revision, digest=row.digest)
            else:
                target = B2Reference(kind=data.source, object_id=row.key.object_id, revision=row.revision,
                                     digest=row.digest)
            if self._visible(evidence, data, target):
                rows.append(dict(name=row.definition.name, target=target.model_dump(exclude_none=True)))
        return page(rows, data)

    def _reference_issues(self, evidence, data):
        data.validate_positions()
        problems = issues(data.content.missing(data.kind))
        for i, use in enumerate(data.references):
            path = f"references.{i}"
            if isinstance(use, Hidden) or not self.docs.reference_visible(evidence, data.domain, use.stored()):
                problems.append(dict(path=path, code="UNRESOLVED_REFERENCE"))
            elif use.usage == "DETERMINISTIC" and (not self.support or self.support(evidence, use.target) is not True):
                problems.append(dict(path=path, code="BINDING_REQUIRED"))
        return problems

    def check(self, evidence, data, **_):
        problems = self._reference_issues(evidence, data)
        if not problems:
            try:
                data.compile()
            except DraftError as exc:
                problems.append(dict(path="content", code=exc.code))
        field, note = REVIEW_POINTS[data.kind]
        return dict(issues=problems, positions=POSITIONS[data.kind],
                    review_points=[dict(path="content.sections." + field, message=note)],
                    anchors=[dict(ref_id=i, position=k, paragraph=p, segment=s) for i, k, p, s in data.content.anchors()])

    def _base(self, evidence, base, *, current=False):
        self.docs.formal_access(evidence, base.asset_id, base.revision)
        head = self.lifecycle.get_lifecycle(evidence, base.asset_id)
        if not head:
            raise DraftError("ASSET_UNAVAILABLE")
        event = head
        if head.revision != base.lifecycle_revision and not current:
            events = self.lifecycle.history(evidence, base.asset_id, after_revision=base.lifecycle_revision - 1, limit=1)
            if not events:
                raise DraftError("ASSET_UNAVAILABLE")
            event = events[0]
        version = event.version
        kind = version.key.ref.kind.name
        if (kind not in self.kinds or event.status != LifecycleStatus.EFFECTIVE or base_of(version) != base
                or current and self.effective.get(evidence, base.asset_id) != version):
            raise DraftError("REVISION_CONFLICT")
        uid = version.key.ref.object_id
        row = self.b3.for_kind(self.kinds[kind]).exact(evidence, uid, base.revision, base.digest)
        return row, kind, "EFFECTIVE" if event == head else "INACTIVE"

    def save(self, evidence, data, *, key, rid, **_):
        original = None
        if data.base:
            row, kind, _ = self._base(evidence, data.base, current=True)
            original, pub = self.docs.original(evidence, data.base)
            if kind != data.kind or original.object_id != row.object_id or pub.digest != row.digest:
                raise DraftError("REVISION_CONFLICT")
        receipt = self.docs.write(evidence, data, key, rid, original)
        return dict(request_id=receipt.request_id, draft_id=receipt.id, draft_revision=receipt.revision,
                    allowed_actions=receipt.allowed_actions, display_status="PENDING", issues=issues(receipt.issues))

    def read(self, evidence, data, **_):
        if isinstance(data, DraftKey):
            doc = self.docs.read(evidence, data.draft_id)
            form = self.form_of(doc)
            meta = dict(draft_id=doc.id, draft_revision=doc.revision, display_status="PENDING",
                        allowed_actions=self.docs.actions(evidence, doc))
        else:
            row, kind, status = self._base(evidence, data)
            meta = dict(base=data.model_dump(), display_status=status, allowed_actions=["read"])
            try:
                doc, pub = self.docs.formal_document(evidence, data.asset_id, str(data.revision), kind=kind)
            except DraftError as exc:
                if exc.code != "ASSET_UNAVAILABLE" or self.reviews.managed(row):
                    raise
                # No trusted inline locations exist for imported snapshots.
                return self._legacy(evidence, row, kind, meta)
            if (pub.digest, pub.lifecycle_revision, doc.object_id) != (row.digest, data.lifecycle_revision, row.object_id):
                raise DraftError("REVISION_CONFLICT")
            form = self.form_of(doc)
            if status == "EFFECTIVE" and self.docs.can_edit(evidence, doc):
                meta["allowed_actions"].append("revise")
        return dict(**meta, **form.model_dump(mode="json", exclude_none=True),
                    owner_display=self.owner(evidence, doc.owner), **self.check(evidence, form))

    def _legacy(self, evidence, row, kind, meta):
        definition = row.definition
        refs = []
        for i, use in enumerate(definition.references):
            uid = f"legacy-{i}"
            item = dict(ref_id=uid, position=use.position, redacted=True)
            if use.mode == "EXACT":
                ref = Use(ref_id=uid, **{k: getattr(use, k) for k in ReferenceUse.model_fields}).stored()
                if self.docs.reference_visible(evidence, definition.domain, ref):
                    item = dict(ref_id=uid, **use.model_dump(mode="json", exclude_none=True))
            refs.append(item)
        return dict(**meta, kind=kind, name=definition.name, domain=definition.domain, references=refs,
                    readonly_reason="NO_EDIT_PROJECTION", professional=definition.model_dump(exclude={"references"}))

    def prepare(self, evidence, doc):
        form = self.form_of(doc)
        if not self.reviews.has_submission(doc) and doc.asset_id:
            row, kind, _ = self._base(evidence, MetricBase(asset_id=doc.asset_id, digest=doc.base_digest,
                                       revision=int(doc.base_version), lifecycle_revision=doc.base_revision), current=True)
            if kind != doc.kind or row.object_id != doc.object_id:
                raise DraftError("REVISION_CONFLICT")
        problems = self.check(evidence, form)["issues"]
        if problems:
            if any(p["code"] == "BINDING_REQUIRED" for p in problems):
                raise DraftError("BINDING_REQUIRED")
            raise IncompleteDefinition(tuple(p["path"] for p in problems))
        if any(getattr(r.target, "object_id", None) == doc.object_id and r.target.source == "B3"
               and r.target.kind == self.kinds[doc.kind] for r in form.references):
            raise DraftError("UNRESOLVED_REFERENCE")
        row = self.reviews.stage(evidence, self.b3.for_kind(self.kinds[doc.kind]), doc, form, form.compile())
        ref = ProfessionalRef(AssetKind[doc.kind], row.object_id)
        return Candidate(ProfessionalVersion(ref, str(row.revision)), row.digest, False)

    def publish(self, evidence, data, *, key, **_):
        result = self.wb.publish(evidence, data.draft_id, data.expected_draft_revision, key=key, kind=data.kind)
        base = MetricBase(asset_id=result.asset_id, revision=int(result.version), digest=result.digest,
                          lifecycle_revision=result.lifecycle_revision)
        return dict(request_id=result.request_id, draft_id=result.id, base=base.model_dump(),
                    display_status="EFFECTIVE", object_id=result.object_id)

    def drafts(self, evidence, data, **_):
        rows = self.wb.catalog(evidence, domain=data.domain, kind=data.kind, query=data.query, status="PENDING")
        return dict(**page([vars(row) for row in rows], data),
                    can_create=self.docs.can_create(evidence, data.domain, data.kind))

    def search(self, evidence, data, **_):
        rows = [dict(base=base_of(version).model_dump(), name=row.definition.name, display_status="EFFECTIVE",
                     kind=data.kind, object_id=row.object_id)
                for version, row in self._current(evidence, data.domain, data.kind)
                if data.query.casefold() in row.definition.name.casefold()]
        return page(rows, data)

    def versions(self, evidence, data, **_):
        events = self.lifecycle.history(evidence, data.asset_id, after_revision=data.after_revision, limit=data.limit)
        items = []
        for event in events:
            if event.status == LifecycleStatus.EFFECTIVE and event.version.key.ref.kind.name in self.kinds:
                try:
                    base = base_of(event.version)
                    row, kind, status = self._base(evidence, base)
                except AuthorizationDenied:
                    continue
                items.append(dict(name=row.definition.name, kind=kind, base=base.model_dump(), display_status=status,
                                  changed_at=event.changed_at.isoformat()))
        return dict(items=items, next_after=events[-1].revision if len(events) == data.limit else None)
