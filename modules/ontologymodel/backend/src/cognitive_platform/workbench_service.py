"""ABC provider for the workbench editing projection, independent of the consumer A4 API."""

from collections.abc import Callable
from dataclasses import dataclass
import hmac
import json

from .domains.a_assets.workbench import Professional, Workbench
from .domains.b_cognition.b1_model import B1Error, Version
from .domains.b_cognition.b2_model import B1Reference
from .domains.b_cognition.draft_mysql import MySQLRepository
from .domains.b_cognition.drafts import DraftError, DraftService, Reference
from .domains.b_cognition.workbench_input import Body, DraftKey, Exact, Masked, Save, Target
from .shared.errors import AuthorizationDenied


KIND = "B31_EXPERIENCE"


@dataclass(frozen=True, repr=False)
class WorkbenchDependencies:
    connect: Callable
    tenant_for: Callable[[object], str]
    packages: Callable[[object, str], tuple[tuple[Version, str], ...]]
    owner_display: Callable[[object, str], str]
    professional: Professional
    audit: Callable[[dict], None]


def issues(paths):
    return [{"path": path, "code": "REQUIRED_FOR_ACTIVATION", "message": "正式提交前请补齐。"}
            for path in paths]


def _actions(actions, extended):
    return [a for a in actions if extended or a != "publish"]


def _exact(asset_id, object_id, version, digest):
    return Exact(asset_id=asset_id, object_id=object_id, revision=int(version), digest=digest).model_dump()


def _row(row, extended):
    selector = ({"draft_id": row.draft_id} if row.draft_id else
                _exact(row.asset_id, row.object_id, row.version, row.digest))
    return dict(selector=selector, draft_revision=row.draft_revision, display_status=row.display_status,
                name=row.name, domain_id=row.domain, kind=row.kind,
                allowed_actions=_actions(row.allowed_actions, extended))


def _reference(use):
    if isinstance(use, Masked):
        return Reference(use.ref_id, use.position, None, True)
    return Reference(use.ref_id, use.position, use.target.model_dump_json(exclude_none=True),
                     purpose=use.purpose, necessity=use.necessity)


def _use(ref):
    fields = dict(ref_id=ref.ref_id, position=ref.position)
    if ref.redacted:
        return dict(**fields, redacted=True)
    return dict(**fields, purpose=ref.purpose, necessity=ref.necessity, mode="EXACT",
                target=Target.model_validate_json(ref.target).model_dump(exclude_none=True))


class LegacyDrafts(DraftService):
    def accepts(self, doc):
        # The old five operations cannot represent linked knowledge or conditional uses.
        return not doc.narrative


class WorkbenchService:
    def __init__(self, deps, assets, lifecycle, b1, semantic, *, cursor_key, **providers):
        if not isinstance(deps, WorkbenchDependencies) or cursor_key is None:
            raise ValueError("Workbench requires explicit dependencies and cursor key")
        if not all(callable(port) for port in (deps.connect, deps.tenant_for, deps.packages,
                                                deps.owner_display, deps.audit, deps.professional.prepare,
                                                deps.professional.binding)):
            raise ValueError("Invalid workbench dependency")
        self._deps = deps
        self._cursor_key = cursor_key
        self._b1 = b1
        self._semantic = semantic
        self.audit = deps.audit
        self._wb = Workbench(assets, lifecycle, deps.professional, tenant_for=deps.tenant_for,
                             draft_repository=MySQLRepository(deps.connect),
                             reference_check=self._check, draft_service=LegacyDrafts, **providers)
        self._drafts = self._wb.drafts
        self.actor = self._drafts.actor

    def _check(self, evidence, domain, ref):
        target = Target.model_validate_json(ref.target)
        unit = B1Reference(**target.model_dump(exclude={"annotation_revision"}))
        if (unit.key(), unit.digest) not in self._deps.packages(evidence, domain):
            raise AuthorizationDenied()
        try:
            if target.annotation_revision is None:
                self._semantic.unit(evidence, unit)
            elif target.annotation_revision != self._semantic.exact_annotation(evidence, unit):
                raise AuthorizationDenied()
        except B1Error as exc:
            if exc.code != "NOT_FOUND":
                raise
            raise AuthorizationDenied() from None

    def _page(self, evidence, data, items, extended):
        # Bind continuation to the authenticated view, including current permissions and edits.
        binding = json.dumps([self._drafts.actor(evidence), data.model_dump(exclude={"cursor"}),
                              extended, items], sort_keys=True, separators=(",", ":")).encode()

        def cursor(offset):
            mac = hmac.digest(self._cursor_key, f"workbench/{offset}/".encode() + binding, "sha256")
            return f"{offset}.{mac.hex()}"

        start = 0
        if data.cursor:
            number = data.cursor.partition(".")[0]
            if not (data.cursor.isascii() and number.isdigit() and len(number) <= 16
                    and hmac.compare_digest(data.cursor, cursor(int(number)))):
                raise DraftError("CURSOR_EXPIRED")
            start = int(number)
        end = start + data.limit
        return dict(items=items[start:end], next_cursor=cursor(end) if end < len(items) else None)

    def search(self, evidence, data, extended, **_):
        rows = self._wb.catalog(evidence, domain=data.domain_id, kind=data.kind, query=data.query,
                                status=data.display_status)
        items = [_row(row, extended) for row in rows]
        return dict(**self._page(evidence, data, items, extended), total=len(items),
                    can_create=self._drafts.can_create(evidence, data.domain_id, data.kind))

    def pick(self, evidence, data, extended, **_):
        def visible(target):
            ref = Reference("candidate", data.position, target.model_dump_json(exclude_none=True))
            return self._drafts.reference_visible(evidence, data.domain_id, ref)

        def label(entity):
            return next((v for v, *_ in entity["labels"] if v), entity["iri"])

        items = []
        parent = data.parent
        for key, digest in self._deps.packages(evidence, data.domain_id):
            scope = dict(domain=key.model.domain, model=key.model.model, version=key.version, digest=digest)
            if parent and (any(getattr(parent, k) != v for k, v in scope.items()) or not visible(parent)):
                continue
            try:
                entities = self._b1.read_search_index(evidence, key, digest)
            except AuthorizationDenied:
                continue
            if parent:
                owner = next((e for e in entities if e["iri"] == parent.iri and "CLASS" in e["kinds"]), None)
                if owner is None:
                    continue
            for entity in entities:
                if entity["external_placeholder"] or parent and parent.iri not in entity["domains"]:
                    continue
                name = (label(owner) + "." if parent else "") + label(entity)
                if data.query.casefold() not in name.casefold():
                    continue
                for kind in (("DATATYPE_PROPERTY", "OBJECT_PROPERTY") if parent else ("CLASS",)):
                    if kind in entity["kinds"]:
                        target = Target(source="B1", **scope, kind=kind, iri=entity["iri"])
                        if visible(target):
                            items.append(dict(label=name[:160], target=target.model_dump(exclude_none=True)))
        return self._page(evidence, data, items, extended)

    def _select(self, evidence, selector):
        if isinstance(selector, DraftKey):
            doc = self._drafts.read(evidence, selector.draft_id, kind=KIND)
            filters = {"draft_id": doc.id}
        else:
            doc, pub = self._drafts.formal_document(evidence, selector.asset_id, str(selector.revision), kind=KIND)
            if doc.object_id != selector.object_id or pub.digest != selector.digest:
                raise DraftError("ASSET_UNAVAILABLE")
            filters = {"asset_id": doc.asset_id}
        for row in self._wb.catalog(evidence, kind=KIND, **filters):
            if _row(row, False)["selector"] == selector.model_dump():
                if row.draft_id and row.draft_revision != doc.revision:
                    raise DraftError("REVISION_CONFLICT")
                return doc, row
        raise DraftError("ASSET_UNAVAILABLE")

    def read(self, evidence, data, extended, **_):
        doc, row = self._select(evidence, data)
        base = _exact(doc.asset_id, doc.object_id, doc.base_version, doc.base_digest) if doc.base_version else None
        owner = self._deps.owner_display(evidence, doc.owner)
        if not isinstance(owner, str) or not 1 <= len(owner) <= 160:
            raise DraftError("UNAVAILABLE")
        return dict(row=_row(row, extended), base=base, owner_display=owner,
                    content=Body.model_validate_json(doc.content).model_dump(),
                    references=[_use(r) for r in doc.references], issues=issues(doc.issues))

    def write(self, evidence, data, extended, *, key, rid):
        options = dict(key=key, client_id=rid)
        refs = tuple(_reference(r) for r in data.references)
        if isinstance(data, Save) or not data.base:
            content = data.content or Body.empty()
            if not content.positions_match(refs):
                raise DraftError("UNRESOLVED_REFERENCE")
            fields = dict(name=data.name, domain=data.domain_id, kind=data.kind,
                          content=content.model_dump_json(), references=refs)
            if isinstance(data, Save):
                result = self._drafts.save(evidence, data.draft_id, data.expected_draft_revision, **fields, **options)
            else:
                result = self._drafts.create(evidence, **fields, **options)
        else:
            doc, _ = self._select(evidence, data.base)
            if doc.domain != data.domain_id:
                raise DraftError("INVALID_REQUEST")
            content = data.content or Body.model_validate_json(doc.content)
            if "references" not in data.model_fields_set:
                refs = None
            if not content.positions_match(doc.references if refs is None else refs):
                raise DraftError("UNRESOLVED_REFERENCE")
            result = self._wb.revise(evidence, doc.asset_id, str(data.base.revision), **options,
                                     edit=(data.name, content.model_dump_json(), refs))
        return dict(draft_id=result.id, draft_revision=result.revision, display_status=result.display_status,
                    allowed_actions=_actions(result.allowed_actions, extended), issues=issues(result.issues),
                    request_id=result.client_request_id or result.request_id)

    def publish(self, evidence, data, *, key, **_):
        result = self._wb.publish(evidence, data.draft_id, data.expected_draft_revision, key=key, kind=KIND)
        return dict(request_id=result.request_id, display_status=result.display_status,
                    lifecycle_revision=result.lifecycle_revision,
                    selector=_exact(result.asset_id, result.object_id, result.version, result.digest))
