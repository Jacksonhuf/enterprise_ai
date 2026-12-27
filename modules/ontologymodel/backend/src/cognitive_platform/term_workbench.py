"""Term authoring, professional review, activation and effective discovery."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from pydantic import ValidationError

from .domains.a_assets.a123_model import AssetKind, ProfessionalRef
from .domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from .domains.a_assets.workbench import Candidate, Workbench
from .domains.b_cognition.b1_model import B1Error
from .domains.b_cognition.b2_model import B1Reference, Key, Term, TermOrigin
from .domains.b_cognition.b2_service import term_confirmation
from .domains.b_cognition.draft_mysql import MySQLRepository
from .domains.b_cognition.drafts import Draft, DraftError, Reference
from .domains.b_cognition.term_drafts import KIND, TermBase, TermDrafts, TermIssue, validate_words
from .domains.b_cognition.workbench_input import TermContent
from .term_sources import TermSources, page, target
from .shared.errors import AuthorizationDenied, InternalCallError
from .shared.security_context import CallMode


class _ExecutionAccess(TermDrafts):
    """Used only to check visibility of formal execution candidates with delegated identity."""
    _mode = CallMode.DELEGATED


@dataclass(frozen=True, repr=False)
class TermWorkbenchDependencies:
    connect: Callable
    tenant_for: Callable[[object], str]
    owner_display: Callable[[object, str], str]
    audit: Callable[[dict], None]
    grant_for: Callable | None = None


def _issues(paths):
    return [dict(path=p, code="REQUIRED_FOR_ACTIVATION", message="请重新选择相关对象和资产名称。") for p in paths]


def _restricted():
    return dict(path="subject", code="UNRESOLVED_REFERENCE", message="请重新核对相关对象。")


def _draft_key(doc):
    return sha256(f"{doc.tenant}/{doc.id}".encode()).hexdigest()


def _base(version):
    return TermBase(asset_id=version.asset_id, revision=int(version.key.version),
                    digest=version.digest, lifecycle_revision=version.lifecycle_revision)


@dataclass(frozen=True)
class TermPublication:
    service: "TermWorkbench"
    confirmation: str | None

    def prepare(self, evidence, doc):
        return self.service.prepare(evidence, doc, self.confirmation)


class TermWorkbench:
    def __init__(self, deps, assets, effective, semantic, b2, lifecycle, reviews, **providers):
        if (b2 is None or not isinstance(deps, TermWorkbenchDependencies)
                or (deps.grant_for is not None and not callable(deps.grant_for))
                or not all(callable(p) for p in (deps.connect, deps.tenant_for, deps.owner_display, deps.audit))):
            raise ValueError("Term workbench requires B2 and trusted draft dependencies")
        self._assets, self._effective, self._semantic, self._b2 = assets, effective, semantic, b2
        self._sources = TermSources(effective, semantic, b2)
        self._lifecycle, self._reviews, self._grant_for = lifecycle, reviews, deps.grant_for
        self._options = dict(tenant_for=deps.tenant_for, reference_check=self._sources.check, **providers)
        self._repository = MySQLRepository(deps.connect)
        self._drafts = TermDrafts(activate=None, repository=self._repository, **self._options)
        self._execution = _ExecutionAccess(activate=None, repository=self._repository, **self._options)
        self._owner = deps.owner_display
        self.actor = self._drafts.actor
        self.audit = deps.audit

    def names(self, evidence, data, **_):
        query = data.query.strip().casefold()
        choices = self._sources.choices(evidence, self._drafts, data.domain, data.subject)
        return page(sorted((item for item in choices if query in item["display_name"].casefold()),
                           key=lambda item: (item["display_name"].casefold(), str(item["name_source"]))), data)

    def _formal(self, evidence, base, access=None):
        access = access or self._drafts
        access.formal_access(evidence, base)
        version = self._effective.get(evidence, base.asset_id)
        if version.key.ref.kind != AssetKind.B2_TERM:
            raise DraftError("ASSET_UNAVAILABLE")
        if (version.key.version != str(base.revision) or version.digest != base.digest
                or version.lifecycle_revision != base.lifecycle_revision):
            raise DraftError("REVISION_CONFLICT")
        key = Key(kind="TERM", object_id=version.key.ref.object_id)
        snapshot = self._b2.get(evidence, key, revision=base.revision)
        asset = self._assets.get_asset(evidence, base.asset_id)
        term = snapshot.definition
        if (type(term) is not Term or snapshot.digest != base.digest or snapshot.key != key
                or snapshot.revision != base.revision or asset.snapshot.ref != version.key.ref):
            raise DraftError("REVISION_CONFLICT")
        return self._document(evidence, asset, base, snapshot, access)

    def _document(self, evidence, asset, base, snapshot, access=None):
        term, key = snapshot.definition, snapshot.key
        tenant, actor = (access or self._drafts).actor(evidence)
        body = TermContent(definition=term.definition, aliases=list(term.aliases))
        body.designation = term.designation
        positions = []
        if term.origin:
            body.source_kind = term.origin.kind
            body.metric_asset_id = term.origin.metric_asset_id
            positions.append("subject")
            if term.origin.kind != "OBJECT":
                positions.append("name_source")
        elif len(term.references) == 1 and term.references[0].kind == "CLASS":
            positions.append("subject")
        refs = tuple(Reference(f"related-{i}", positions[i] if i < len(positions) else "related",
                               r.model_dump_json()) for i, r in enumerate(term.references))
        return Draft(uuid4().hex, tenant, asset.responsibility.owner.subject, actor, term.name, term.domain, KIND,
                     body.model_dump_json(exclude_none=True), refs, asset_id=base.asset_id,
                     base_revision=base.lifecycle_revision, base_version=str(base.revision),
                     base_digest=base.digest, object_id=key.object_id)

    def drafts(self, evidence, data, **_):
        return self._drafts.search(evidence, data)

    def _matches(self, evidence, doc, domain, name, aliases):
        exclude = Key(kind="TERM", object_id=doc.object_id) if doc else None
        return self._b2.check_term_names(evidence, domain=domain, name=name, aliases=tuple(aliases), exclude=exclude)

    def _checked(self, doc, matches):
        result = dict(check_status="CHECKED", conflicts=matches)
        if doc and matches:
            result["confirmation"] = term_confirmation(_draft_key(doc), doc.revision,
                                                       [(m["object_id"], m["revision"]) for m in matches])
        return result

    def _name(self, evidence, data):
        return self._sources.resolve(evidence, self._drafts, data.domain, data.subject,
                                     data.name_source.model_dump())["display_name"]

    def conflicts(self, evidence, data, **_):
        doc = None
        if data.draft_id:
            doc = self._drafts.read(evidence, data.draft_id, kind=KIND)
        elif data.base:
            doc = self._formal(evidence, data.base)
        if doc and doc.domain != data.domain:
            raise DraftError("INVALID_REQUEST")
        aliases = data.aliases
        if aliases is None:
            aliases = TermContent.model_validate_json(doc.content).aliases if doc else []
        name = self._name(evidence, data)
        validate_words(name, aliases)
        matches = self._matches(evidence, doc, data.domain, name, aliases)
        saved = None
        if data.draft_id and doc.name == name:
            content = TermContent.model_validate_json(doc.content)
            if aliases == content.aliases:
                choice = self._sources.stored(evidence, self._drafts, doc, content)
                if choice["name_source"] == data.name_source.model_dump() and target(doc.references[0]) == data.subject:
                    saved = doc
        return self._checked(saved, matches)

    def save(self, evidence, data, *, key, rid, **_):
        receipt = self._drafts.save_term(evidence, data, self._formal, self._name(evidence, data), key=key, rid=rid)
        result = dict(draft_id=receipt.id, draft_revision=receipt.revision, request_id=receipt.client_request_id,
                      display_status="PENDING", allowed_actions=receipt.allowed_actions, issues=_issues(receipt.issues))
        # Preflight is advisory and separately authorized. Never undo or misreport a committed save.
        try:
            doc = self._drafts.read(evidence, receipt.id, kind=KIND)
            if doc.revision != receipt.revision:
                return dict(result, check_status="STALE")
            if any(r.position != "related" and r.redacted for r in doc.references):
                result["issues"].append(_restricted())
                return dict(result, check_status="DENIED")
            content = TermContent.model_validate_json(doc.content)
            matches = self._matches(evidence, doc, doc.domain, doc.name, content.aliases)
        except AuthorizationDenied:
            return dict(result, check_status="DENIED")
        except (InternalCallError, TimeoutError):
            return dict(result, check_status="UNAVAILABLE")
        return dict(result, **self._checked(doc, matches))

    def read(self, evidence, data, **_):
        if isinstance(data, TermBase):
            doc = self._formal(evidence, data)
            extra = dict(display_status="EFFECTIVE", base=data.model_dump(),
                         allowed_actions=self._drafts.formal_actions(evidence, doc))
        else:
            doc = self._drafts.read(evidence, data.draft_id, kind=KIND)
            extra = dict(display_status="PENDING", draft_id=doc.id, draft_revision=doc.revision,
                         editor_display=self._owner(evidence, doc.editor), allowed_actions=self._drafts.actions(evidence, doc))
            if doc.asset_id:
                extra["base"] = dict(asset_id=doc.asset_id, revision=int(doc.base_version),
                                     digest=doc.base_digest, lifecycle_revision=doc.base_revision)
        content = TermContent.model_validate_json(doc.content)
        issues = _issues(doc.issues)
        for ref in doc.references:
            if ref.position == "name_source":
                continue
            if ref.position != "subject":
                extra["has_preserved_references"] = True
            else:
                try:
                    if ref.redacted or (isinstance(data, TermBase) and not self._drafts.reference_visible(
                            evidence, doc.domain, ref)):
                        raise AuthorizationDenied()
                    subject = B1Reference.model_validate_json(ref.target)
                    extra["subject_name"] = self._semantic.unit_name(evidence, subject)
                    extra["subject"] = subject.model_dump()
                except (AuthorizationDenied, B1Error):
                    extra["subject_redacted"] = True
                    issues.append(_restricted())
        name = doc.name
        if content.source_kind:
            try:
                choice = self._sources.stored(evidence, self._drafts, doc, content)
                extra.update(name_source=choice["name_source"], source_description=choice["source_description"])
            except (TermIssue, AuthorizationDenied, B1Error):
                name = None
                extra["name_source_redacted"] = True
                issues.append(dict(path="name_source", code="UNRESOLVED_REFERENCE", message="请重新选择资产名称。"))
        if issues:
            extra["allowed_actions"] = tuple(a for a in extra["allowed_actions"] if a != "publish")
        return dict(name=name, kind=KIND, domain=doc.domain, owner_display=self._owner(evidence, doc.owner),
                    definition=content.definition, aliases=content.aliases, issues=issues, **extra)

    def prepare(self, evidence, doc, confirmation):
        content = TermContent.model_validate_json(doc.content)
        self._sources.stored(evidence, self._drafts, doc, content)
        validate_words(doc.name, content.aliases, content.definition)
        origin = TermOrigin(kind=content.source_kind, metric_asset_id=content.metric_asset_id,
                            draft_key=_draft_key(doc), draft_revision=doc.revision)
        try:
            term = Term(name=doc.name, domain=doc.domain, definition=content.definition, origin=origin,
                        aliases=tuple(content.aliases), designation=content.designation,
                        references=tuple(target(r) for r in doc.references))
        except ValidationError:
            raise DraftError("INVALID_REQUEST") from None
        key = Key(kind="TERM", object_id=doc.object_id)
        base = int(doc.base_version) if doc.base_version else None
        if base and self._b2.get(evidence, key, revision=base).digest != doc.base_digest:
            raise DraftError("REVISION_CONFLICT")
        row = self._b2.stage_term(evidence, key, term, base, confirmation)
        self._b2.review_term(evidence, row, self._reviews, self._grant_for)
        ref = ProfessionalRef(AssetKind.B2_TERM, doc.object_id)
        return Candidate(ProfessionalVersion(ref, str(row.revision)), row.digest, False)

    def publish(self, evidence, data, *, key, **_):
        # Bind the confirmation to this call only, including on a retry.
        wb = Workbench(self._assets, self._lifecycle, TermPublication(self, data.confirmation),
                       draft_repository=self._repository, draft_service=TermDrafts, **self._options)
        result = wb.drafts.publish_term(evidence, data, key)
        base = TermBase(asset_id=result.asset_id, revision=int(result.version), digest=result.digest,
                        lifecycle_revision=result.lifecycle_revision)
        # A replay is a receipt of the original activation, never a fresh authorization.
        try:
            self._drafts.formal_access(evidence, base)
            actions = ["read"]
        except AuthorizationDenied:
            actions = []
        return dict(request_id=result.request_id, draft_id=result.id, display_status=result.display_status,
                    base=base.model_dump(), **base.model_dump(), allowed_actions=actions)

    def execution_targets(self, evidence, domain, name, *, subject=None):
        """Return exact effective targets. The caller must disambiguate before dispatch."""
        from .domains.b_cognition.term_drafts import TermQuery

        query = TermQuery(domain=domain, query=name).query.strip().casefold()
        if not query:
            raise TermIssue("query", "INVALID_REQUEST")
        if subject is not None:
            subject = B1Reference.model_validate(subject)
            if subject.domain != domain or subject.kind != "CLASS":
                raise TermIssue("subject", "INVALID_REQUEST")
        matches = {}
        aliases = {}
        context = self._options["identity_provider"].authenticate(evidence)
        access = self._execution if context.mode == CallMode.DELEGATED else self._drafts
        access.actor(evidence)
        for version, row in self._sources.current(evidence, "TERM", domain):
            term = row.definition
            if not term.origin or query not in {s.casefold() for s in (term.name, *term.aliases)}:
                continue
            try:
                doc = self._formal(evidence, _base(version), access)
                selected = self._sources.stored(evidence, access, doc, TermContent.model_validate_json(doc.content))
            except (AuthorizationDenied, TermIssue, B1Error):
                continue
            root = term.references[0]
            if subject is not None and subject != root:
                continue
            source = selected["name_source"]
            if source["kind"] == "METRIC":
                aliases[source["asset_id"]] = source["target"]
                continue
            field = source.get("target", root.model_dump())
            model_id = self._assets.find_by_professional_ref(
                evidence, ProfessionalRef(AssetKind.B1_MODEL, root.model, root.domain))
            if model_id:
                matches[(model_id, root.iri, field["iri"])] = dict(
                    capability_type="RELATIONAL_SEMANTIC_QUERY", name=term.name, kind=source["kind"],
                    target=dict(asset_id=model_id, asset_version=root.version),
                    subject=root.model_dump(), field=field)
        for version, row in self._sources.current(evidence, "METRIC", domain):
            metric = row.definition
            ref = aliases.get(version.asset_id)
            alias = ref and (ref["object_id"], ref["revision"], ref["digest"]) == (
                row.key.object_id, row.revision, row.digest)
            if not alias and query != metric.name.casefold():
                continue
            if (subject is not None and subject not in metric.references
                    and getattr(metric.expression, "grain", None) != subject):
                continue
            base = _base(version)
            try:
                access.formal_access(evidence, base)
            except AuthorizationDenied:
                continue
            matches[(base.asset_id,)] = dict(
                capability_type="BASIC_METRIC", name=metric.name, kind="METRIC", unit=metric.unit,
                target=dict(asset_id=base.asset_id, asset_version=str(row.revision)), base=base.model_dump())
        return [matches[key] for key in sorted(matches)]

    def search(self, evidence, data, **_):
        query = data.query.strip().casefold()
        items = []
        for version, row in self._sources.current(evidence, "TERM", data.domain):
            term = row.definition
            fields = ["name"] if query in term.name.casefold() else []
            if query and any(query in value.casefold() for value in term.aliases):
                fields.append("aliases")
            if not fields:
                continue
            base = _base(version)
            try:
                doc = self._formal(evidence, base)
                if term.origin:
                    self._sources.stored(evidence, self._drafts, doc, TermContent.model_validate_json(doc.content))
            except (AuthorizationDenied, TermIssue):
                continue
            items.append(dict(name=term.name, kind=KIND, domain=term.domain, base=base.model_dump(),
                              display_status="EFFECTIVE", matched_fields=fields, definition_excerpt=term.definition[:240],
                              allowed_actions=self._drafts.formal_actions(evidence, doc)))
        items.sort(key=lambda item: (item["name"].casefold(), item["base"]["asset_id"]))
        return page(items, data)

    def versions(self, evidence, data, **_):
        asset = self._assets.get_asset(evidence, data.asset_id)
        ref = asset.snapshot.ref
        if ref.kind != AssetKind.B2_TERM:
            raise DraftError("ASSET_UNAVAILABLE")
        events = self._lifecycle.history(evidence, data.asset_id, after_revision=data.after_revision, limit=data.limit)
        head = self._lifecycle.get_lifecycle(evidence, data.asset_id)
        items = []
        for event in events:
            if event.status != LifecycleStatus.EFFECTIVE:
                continue
            version = event.version
            if version.key.ref != ref or version.asset_id != data.asset_id:
                raise DraftError("STATUS_UNAVAILABLE")
            base = _base(version)
            try:
                self._drafts.formal_access(evidence, base)
                row = self._b2.get(evidence, Key(kind="TERM", object_id=ref.object_id), revision=base.revision)
                if event == head and self._effective.get(evidence, data.asset_id) != version:
                    continue
            except AuthorizationDenied:
                continue
            if row.digest != version.digest:
                raise DraftError("REVISION_CONFLICT")
            name = row.definition.name
            if row.definition.origin:
                doc = self._document(evidence, asset, base, row)
                if any(r.position != "related" and not self._drafts.reference_visible(evidence, doc.domain, r)
                       for r in doc.references):
                    name = None
            items.append(dict(base=base.model_dump(), name=name, aliases=list(row.definition.aliases),
                              definition=row.definition.definition, changed_at=event.changed_at.isoformat(),
                              display_status="EFFECTIVE" if event == head else "INACTIVE"))
        return dict(items=items, next_after=events[-1].revision if len(events) == data.limit else None)
