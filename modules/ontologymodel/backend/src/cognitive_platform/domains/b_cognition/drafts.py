"""Business draft service. No storage or G policy is installed on startup."""

from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
import json
from threading import RLock
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied, InternalCallError
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .b2_model import Name, Token
from .workbench_input import Body, ModelContent, TermContent


class DraftError(InternalCallError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Reference:
    ref_id: str
    position: str
    target: str | None
    redacted: bool = False
    purpose: str | None = None
    necessity: str | None = None


@dataclass(frozen=True)
class Draft:
    id: str
    tenant: str
    owner: str
    editor: str
    name: str
    domain: str
    kind: str
    content: str
    references: tuple[Reference, ...]
    revision: int = 1
    asset_id: str | None = None
    base_revision: int = 0
    base_version: str | None = None
    base_digest: str | None = None
    object_id: str = ""

    @property
    def narrative(self):
        if self.kind not in ("B31_EXPERIENCE", "B33_JUDGMENT", "B34_DECISION", "B35_ACTION"):
            return False
        try:
            value = json.loads(self.content)
        except ValueError:
            return False
        return isinstance(value, dict) and "sections" in value

    @property
    def issues(self):
        if self.kind == "B2_TERM" and self.content.startswith("{"):
            return TermContent.model_validate_json(self.content).missing()
        if self.kind == "B1_MODEL":
            return ModelContent.model_validate_json(self.content).missing()
        if self.kind == "B32_METHOD" and self.content.startswith("{"):
            from .method_drafts import content
            return content(self).missing(self.kind)
        if self.narrative:
            from .knowledge_drafts import content
            return content(self).missing(self.kind)
        if self.kind == "B31_EXPERIENCE" and self.content:
            try:
                return Body.model_validate_json(self.content).missing()
            except ValidationError:
                return ("content",)
        return () if self.content.strip() else ("content",)

    display_status = "PENDING"


@dataclass(frozen=True)
class VersionContent:
    asset_id: str
    version: str
    digest: str
    content: str
    references: tuple[Reference, ...]


@dataclass(frozen=True)
class Receipt:
    id: str
    revision: int
    owner: str
    editor: str
    issues: tuple[str, ...]
    request_id: str
    allowed_actions: tuple[str, ...]
    display_status: str = "PENDING"
    client_request_id: str | None = None


@dataclass(frozen=True)
class Change:
    request_id: str
    actor: str
    action: str
    previous_revision: int | None
    revision: int
    changed_at: datetime


_NAME = TypeAdapter(Name)
_TOKEN = TypeAdapter(Token)
_KINDS = {"B2_TERM", "B2_METRIC", "B2_RULE", "B31_EXPERIENCE", "B32_METHOD",
          "B33_JUDGMENT", "B34_DECISION", "B35_ACTION"}


def _validate(value, adapter=_TOKEN):
    try:
        return adapter.validate_python(value, strict=True)
    except ValidationError:
        raise DraftError("INVALID_REQUEST") from None


@dataclass(frozen=True)
class Published:
    id: str
    asset_id: str
    version: str
    digest: str
    lifecycle_revision: int
    request_id: str
    display_status: str = "EFFECTIVE"
    object_id: str | None = None
    domain: str | None = None


@dataclass(frozen=True)
class Pending:
    slot: str
    request_id: str
    body_digest: str | None = None


@dataclass(frozen=True)
class Entry:
    doc: Draft
    published: Published | None = None
    pending: Pending | None = None


def _fields(value):
    fields = asdict(value)
    # Preserve the original idempotency digest of pre-HTTP references.
    if isinstance(value, Reference) and value.purpose is None and value.necessity is None:
        del fields["purpose"], fields["necessity"]
    return fields


def _digest(value):
    try:
        encoded = json.dumps(value, default=_fields, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        raise DraftError("INVALID_REQUEST") from None
    return sha256(encoded.encode()).hexdigest()


class _MemoryRepository:
    """Single-process fixture when no repository is injected."""

    def __init__(self):
        self._lock = RLock()
        self._entries = {}
        self._operations = {}

    def transaction(self, *, readonly=False):
        return self

    def __enter__(self):
        self._lock.acquire()
        return self

    def __exit__(self, *args):
        self._lock.release()

    def get(self, tenant, draft_id):
        return self._entries.get((tenant, draft_id))

    def entries(self, tenant):
        return tuple(e for (t, _), e in self._entries.items() if tenant == t)

    def formal(self, tenant, asset_id, version):
        return next((e for e in self.entries(tenant) if e.published and e.doc.asset_id == asset_id
                     and e.published.version == version), None)

    def put(self, entry, previous):
        doc = entry.doc
        if previous is None and doc.asset_id and any(
            e.doc.asset_id == doc.asset_id and not e.published for e in self.entries(doc.tenant)
        ):
            raise DraftError("REVISION_CONFLICT")
        self._entries[doc.tenant, doc.id] = entry

    def replay(self, tenant, slot):
        saved = self._operations.get((tenant, slot))
        return saved[:2] if saved else None

    def record(self, tenant, slot, digest, receipt, change):
        self._operations[tenant, slot] = (digest, receipt, change)

    def changes(self, tenant, draft_id):
        return tuple(change for (t, _), (_, receipt, change) in self._operations.items()
                     if t == tenant and receipt.id == draft_id)


class DraftService:
    _mode = CallMode.DIRECT

    def __init__(self, *, tenant_for, identity_provider, policy_provider, activate, repository=None,
                 reference_check=None):
        self._activate = activate
        self._identity = identity_provider
        self._tenant_for = tenant_for
        self._access = AccessControl(identity_provider, policy_provider)
        self._repository = _MemoryRepository() if repository is None else repository
        self._reference_check = reference_check

    def actor(self, evidence):
        return self._actor(evidence)

    def _actor(self, evidence):
        try:
            context = self._identity.authenticate(evidence)
            tenant = self._tenant_for(evidence)
        except Exception:
            raise DraftError("AUTHENTICATION_REQUIRED") from None
        if not isinstance(context, SecurityContext) or context.mode != self._mode or not tenant:
            raise DraftError("AUTHENTICATION_REQUIRED")
        return _validate(tenant), context.user.subject

    def _allow(self, evidence, action, tenant, *scope):
        self._access.authorize(evidence, AccessRequest(
            "draft." + action, "b.workbench", frozenset((f"tenant/{tenant}", *scope)),
        ))

    def accepts(self, doc):
        return True

    def _get(self, store, tenant, draft_id):
        doc = store.get(tenant, _validate(draft_id))
        if doc is None or not self.accepts(doc.doc):
            raise DraftError("ASSET_UNAVAILABLE")
        return doc

    def _visible(self, evidence, tenant, ref, domain):
        try:
            self._allow(evidence, "reference", tenant, f"target/{ref.target}", f"position/{ref.position}")
            if self._reference_check is not None:
                self._reference_check(evidence, domain, ref)
            return True
        except AuthorizationDenied:
            return False

    def _references(self, evidence, tenant, refs, previous=(), *, domain):
        if type(refs) is not tuple or len(refs) > 32:
            raise DraftError("INVALID_REQUEST")
        old = {(ref.ref_id, ref.position): ref for ref in previous}
        result = {}
        for ref in refs:
            if (type(ref) is not Reference or type(ref.redacted) is not bool
                    or type(ref.ref_id) is not str or ref.ref_id in result):
                raise DraftError("UNRESOLVED_REFERENCE")
            key = (_validate(ref.ref_id), _validate(ref.position))
            if ref.redacted:
                if ref.target is not None or key not in old:
                    raise DraftError("UNRESOLVED_REFERENCE")
                ref = old[key]
            elif type(ref.target) is not str or not ref.target.strip() or not self._visible(evidence, tenant, ref, domain):
                raise DraftError("UNRESOLVED_REFERENCE")
            result[ref.ref_id] = ref
        return tuple(result.values())

    def _write(self, evidence, action, draft_id, expected, key, body, operation=None, *,
               client_id=None, kind=None, domain=None):
        tenant, user = self._actor(evidence)
        if type(key) is not str or not key.strip() or len(key) > 128:
            raise DraftError("INVALID_REQUEST")
        if action in ("save", "publish") and (not draft_id or type(expected) is not int or expected < 1):
            raise DraftError("INVALID_REQUEST")
        scope = (f"draft/{draft_id}",) if draft_id else (f"domain/{body[1]}", f"kind/{body[2]}")
        if action == "revise":
            scope += (f"asset/{body[3]}",)
        target = body[3] if action == "revise" else draft_id
        slot = _digest((tenant, user, action, target, key))
        digest = _digest((expected, body))
        with self._repository.transaction() as store:
            entry = self._get(store, tenant, draft_id) if draft_id else None
            if entry and kind is not None and entry.doc.kind != kind:
                raise DraftError("ASSET_UNAVAILABLE")
            if entry and domain is not None and entry.doc.domain != domain:
                raise DraftError("INVALID_REQUEST")
            self._allow(evidence, action, tenant, *scope)
            prior = store.replay(tenant, slot)
            if prior:
                if prior[0] != digest:
                    raise DraftError("IDEMPOTENCY_CONFLICT")
                receipt = prior[1]
                if isinstance(receipt, Receipt):
                    self._get(store, tenant, receipt.id)
                    # Replay the original operation, not the current lifecycle state.
                    actions = self._draft_actions(evidence, tenant, receipt.id)
                    if "read" not in actions:
                        raise AuthorizationDenied()
                    return replace(receipt, allowed_actions=actions)
                return receipt
            pending = entry.pending if entry else None
            if pending:
                if slot != pending.slot:
                    raise DraftError("COMMIT_UNKNOWN")
                if expected != entry.doc.revision or pending.body_digest and pending.body_digest != digest:
                    raise DraftError("IDEMPOTENCY_CONFLICT")
            if entry and (entry.doc.revision != expected or entry.published):
                raise DraftError("REVISION_CONFLICT")
            if action != "publish":
                doc = operation(entry.doc if entry else None, tenant, user)
                actions = self._draft_actions(evidence, tenant, doc.id)
                if "read" not in actions:
                    raise AuthorizationDenied()
                receipt = Receipt(doc.id, doc.revision, doc.owner, doc.editor, doc.issues, uuid4().hex,
                                  actions, client_request_id=client_id)
                store.put(Entry(doc), expected)
                change = Change(receipt.request_id, user, action, expected, doc.revision, datetime.now(UTC))
                store.record(tenant, slot, digest, receipt, change)
                return receipt
            self._references(evidence, tenant, entry.doc.references, domain=entry.doc.domain)
            if not pending:
                entry = replace(entry, pending=Pending(slot, uuid4().hex, digest))
                store.put(entry, expected)

        # Commit the request ID before A1/A6 can make any independent commit.
        try:
            return self._finish(evidence, user, entry, digest, recovering=bool(pending))
        except DraftError as exc:
            if exc.code == "STORAGE_ERROR":
                raise DraftError("COMMIT_UNKNOWN") from None
            raise

    def _finish(self, evidence, user, entry, digest, *, recovering):
        doc, pending = entry.doc, entry.pending

        unresolved = recovering and not doc.issues

        def authorize():
            if self._actor(evidence) != (doc.tenant, user):
                raise AuthorizationDenied()
            self._allow(evidence, "publish", doc.tenant, f"draft/{doc.id}")
            self._references(evidence, doc.tenant, doc.references, domain=doc.domain)

        def recheck():
            nonlocal unresolved
            unresolved = False
            authorize()

        with self._repository.transaction() as store:
            # Lock just this draft. A second worker may have completed the same request.
            current = self._get(store, doc.tenant, doc.id)
            if current != entry:
                if current.published and current.published.request_id == pending.request_id:
                    authorize()
                    return current.published
                raise DraftError("REVISION_CONFLICT")
            try:
                authorize()
                result = self._activate(evidence, doc, pending.request_id, recheck, recovering=recovering)
            except TimeoutError:
                raise DraftError("COMMIT_UNKNOWN") from None
            except InternalCallError as exc:
                if getattr(exc, "code", None) in ("COMMIT_OUTCOME_UNKNOWN", "COMMIT_UNKNOWN", "STATUS_UNAVAILABLE"):
                    raise DraftError("COMMIT_UNKNOWN") from None
                if unresolved:
                    raise
                # Definite rejection before activation. Commit the release before raising.
                failure = exc
                store.put(Entry(doc), doc.revision)
            else:
                store.put(Entry(replace(doc, asset_id=result.asset_id), result), doc.revision)
                change = Change(result.request_id, user, "publish", doc.revision, doc.revision, datetime.now(UTC))
                store.record(doc.tenant, pending.slot, digest, result, change)
                return result
        raise failure

    def _draft_actions(self, evidence, tenant, draft_id):
        actions = []
        for action in ("read", "save", "publish"):
            try:
                self._allow(evidence, action, tenant, f"draft/{draft_id}")
                actions.append(action)
            except AuthorizationDenied:
                continue
        return tuple(actions)

    def can_create(self, evidence, domain, kind):
        tenant, _ = self._actor(evidence)
        if type(kind) is not str or kind not in _KINDS | {"B1_MODEL"}:
            return False
        try:
            self._allow(evidence, "create", tenant, f"domain/{_validate(domain)}", f"kind/{kind}")
            return True
        except AuthorizationDenied:
            return False

    def create(self, evidence, name, domain, kind, *, key, content="", references=(), client_id=None):
        name, domain = _validate(name, _NAME), _validate(domain)
        if type(kind) is not str or kind not in _KINDS or type(content) is not str:
            raise DraftError("INVALID_REQUEST")

        def insert(_, tenant, user):
            refs = self._references(evidence, tenant, references, domain=domain)
            uid = uuid4().hex
            doc = Draft(uid, tenant, user, user, name, domain, kind, content, refs, object_id=uid)
            return doc

        return self._write(evidence, "create", None, None, key, (name, domain, kind, content, references),
                           insert, client_id=client_id)

    def _revise(self, evidence, original, published, lifecycle_revision, *, key, client_id=None, edit=None):
        def insert(_, tenant, user):
            if original.tenant != tenant:
                raise DraftError("ASSET_UNAVAILABLE")
            doc = replace(original, id=uuid4().hex, editor=user, revision=1,
                          base_revision=lifecycle_revision, base_version=published.version,
                          base_digest=published.digest)
            if edit is not None:
                name, content, references = edit
                refs = self._references(evidence, tenant, references, domain=doc.domain) if references is not None else doc.references
                doc = replace(doc, name=_validate(name, _NAME), references=refs,
                              content=doc.content if content is None else content)
            return doc

        body = (original.id, original.domain, original.kind, original.asset_id)
        if edit is not None:
            body += (edit,)
        return self._write(evidence, "revise", None, None, key, body, insert, client_id=client_id)

    def changes(self, evidence, draft_id):
        tenant, _ = self._actor(evidence)
        with self._repository.transaction(readonly=True) as store:
            self._get(store, tenant, draft_id)
            self._allow(evidence, "audit", tenant, f"draft/{draft_id}")
            return store.changes(tenant, draft_id)

    def save(self, evidence, draft_id, expected, *, name, content, references=None, key,
             client_id=None, kind=None, domain=None):
        name = _validate(name, _NAME)
        if type(content) is not str:
            raise DraftError("INVALID_REQUEST")

        def update(doc, tenant, user):
            refs = doc.references if references is None else self._references(
                evidence, tenant, references, doc.references, domain=doc.domain)
            updated = replace(doc, name=name, content=content, references=refs, editor=user,
                              revision=doc.revision + 1)
            return updated

        return self._write(evidence, "save", draft_id, expected, key, (name, content, references), update,
                           client_id=client_id, kind=kind, domain=domain)

    def read(self, evidence, draft_id, *, kind=None):
        tenant, _ = self._actor(evidence)
        with self._repository.transaction(readonly=True) as store:
            entry = self._get(store, tenant, draft_id)
            doc = entry.doc
            if entry.published or kind and doc.kind != kind:
                raise DraftError("ASSET_UNAVAILABLE")
            self._allow(evidence, "read", tenant, f"draft/{draft_id}")
            if entry.pending:
                raise DraftError("COMMIT_UNKNOWN")
            return replace(doc, references=self._masked(evidence, doc))

    def _masked(self, evidence, doc):
        return tuple(r if self._visible(evidence, doc.tenant, r, doc.domain) else Reference(r.ref_id, r.position, None, True)
                     for r in doc.references)

    def _formal(self, evidence, asset_id, version):
        tenant, _ = self._actor(evidence)
        with self._repository.transaction(readonly=True) as store:
            entry = store.formal(tenant, asset_id, version)
            if entry is None or not self.accepts(entry.doc):
                raise DraftError("ASSET_UNAVAILABLE")
            self._allow(evidence, "formal.read", tenant, f"asset/{asset_id}", f"version/{version}")
            return entry.doc, entry.published

    def read_version(self, evidence, asset_id, version):
        doc, published = self._formal(evidence, asset_id, version)
        return VersionContent(asset_id, version, published.digest, doc.content, self._masked(evidence, doc))

    def formal_document(self, evidence, asset_id, version, *, kind=None):
        doc, published = self._formal(evidence, asset_id, version)
        if kind and doc.kind != kind:
            raise DraftError("ASSET_UNAVAILABLE")
        return replace(doc, references=self._masked(evidence, doc)), published

    def reference_visible(self, evidence, domain, ref):
        tenant, _ = self._actor(evidence)
        return self._visible(evidence, tenant, ref, domain)

    def versions(self, evidence, *, domain=None, kind=None, draft_id=None, asset_id=None):
        """Return authorized management metadata only. Never expose unfiltered draft bodies."""
        tenant, _ = self._actor(evidence)
        with self._repository.transaction(readonly=True) as store:
            result = []
            entries = store.entries(tenant)
            pending = {e.doc.asset_id for e in entries if not e.published}
            for entry in entries:
                doc, published = entry.doc, entry.published
                if (not self.accepts(doc) or (kind and doc.kind != kind) or (domain and doc.domain != domain)
                        or (draft_id and doc.id != draft_id) or (asset_id and doc.asset_id != asset_id)):
                    continue
                try:
                    if published:
                        self._allow(evidence, "formal.read", tenant, f"asset/{published.asset_id}",
                                    f"version/{published.version}")
                    else:
                        self._allow(evidence, "read", tenant, f"draft/{doc.id}")
                except AuthorizationDenied:
                    continue
                actions = ("read",)
                if published:
                    if doc.asset_id not in pending:
                        try:
                            self._allow(evidence, "revise", tenant, f"domain/{doc.domain}",
                                        f"kind/{doc.kind}", f"asset/{doc.asset_id}")
                            actions += ("revise",)
                        except AuthorizationDenied:
                            pass
                elif entry.pending:
                    raise DraftError("COMMIT_UNKNOWN")
                else:
                    actions = self._draft_actions(evidence, tenant, doc.id)
                result.append((replace(doc, content="", references=()), published, actions))
            return tuple(result)

    def copy_version(self, evidence, asset_id, version, current_revision, *, key, client_id=None, edit=None):
        doc, published = self._formal(evidence, asset_id, version)
        return self._revise(evidence, doc, published, current_revision(), key=key, client_id=client_id, edit=edit)

    def publish(self, evidence, draft_id, expected, *, key, kind=None):
        return self._write(evidence, "publish", draft_id, expected, key, (), kind=kind)
