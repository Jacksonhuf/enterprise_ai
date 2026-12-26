"""Manage professional snapshots and preserve the published B3.2 entry point."""

from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .b1_model import token
from .b32_model import local_positions
from .b3_model import DEFINITIONS, B3Error, fingerprint, snapshot


def scope(object_id, revision=None):
    return professional_scope("B3.2", object_id, revision)


def professional_scope(kind, object_id, revision=None):
    if not token(object_id) or revision is not None and not _revision(revision):
        raise AuthorizationDenied()
    base = f"b32/method/{object_id}" if kind == "B3.2" else f"b3/{kind}/{object_id}"
    return base if revision is None else f"{base}/version/{revision}"


def _revision(revision):
    return type(revision) is int and 0 < revision < 2**63


class CategoryService:
    def __init__(self, kind, repository, *, access, references):
        self._repository, self._access, self._references = repository, access, references
        self._kind = kind
        self._prefix = "b32" if kind == "B3.2" else "b3"
        self._resource = "b32.method" if kind == "B3.2" else "b3.knowledge"

    def _scope(self, object_id, revision=None):
        return professional_scope(self._kind, object_id, revision)

    def _domain(self, domain):
        return f"{self._prefix}/domain/{domain}"

    def _allow(self, evidence, action, *scopes):
        self._access.authorize(evidence, AccessRequest(f"{self._prefix}.{action}", self._resource, frozenset(scopes)))

    def _visible(self, evidence, row):
        self._allow(evidence, "read", self._scope(row.object_id), self._scope(row.object_id, row.revision),
                    self._domain(row.definition.domain))

    def get(self, evidence, object_id, *, revision=None):
        self._allow(evidence, "read", self._scope(object_id), self._scope(object_id, revision))
        with self._repository.transaction(readonly=True) as store:
            row = store.get(object_id, revision)
        if row is None:
            raise AuthorizationDenied()
        self._visible(evidence, row)
        return row

    def exact(self, evidence, object_id, revision, digest):
        if not _revision(revision):
            raise AuthorizationDenied()
        row = self.get(evidence, object_id, revision=revision)
        if row.digest != digest:
            raise AuthorizationDenied()
        return row

    def dependencies(self, evidence, object_id, revision, digest, *, local=None):
        definition = self.exact(evidence, object_id, revision, digest).definition
        uses = definition.references
        if local is not None:
            positions = local_positions(definition, local) | {"method", "inputs", "outputs"}
            uses = tuple(use for use in uses if use.position in positions)
        return tuple(dict.fromkeys(item for use in uses for item in (use.criterion(), use) if item))

    def _page(self, evidence, rows, limit, match):
        visible = []
        for row in rows:
            try:
                self._visible(evidence, row)
            except AuthorizationDenied:
                continue
            if match(row):
                visible.append(row)
                if len(visible) > limit:
                    break
        return tuple(visible[:limit]), len(visible) > limit

    def list(self, evidence, domains, *, query=None, after=None, limit=20):
        if (type(domains) is not tuple or not 1 <= len(domains) <= 32 or not all(map(token, domains))
                or after is not None and not token(after) or type(limit) is not int or not 1 <= limit <= 32
                or query is not None and (type(query) is not str or not 1 <= len(query.strip()) <= 160)):
            raise B3Error("INVALID_INPUT")
        catalog = "b32/catalog" if self._kind == "B3.2" else f"b3/{self._kind}/catalog"
        scopes = (catalog, *(self._domain(domain) for domain in domains))
        self._allow(evidence, "list", *scopes)
        term = query.strip().casefold() if query is not None else None
        with self._repository.transaction(readonly=True) as store:
            rows, more = self._page(evidence, store.current(domains, after or ""), limit, lambda row:
                                    term is None or any(term in name.casefold() for name in
                                                        (row.definition.name, *row.definition.aliases)))
        self._allow(evidence, "list", *scopes)
        return rows, rows[-1].object_id if more else None

    def history(self, evidence, object_id, *, after=0, limit=20):
        if (type(after) is not int or not 0 <= after < 2**63
                or type(limit) is not int or not 1 <= limit <= 32):
            raise B3Error("INVALID_INPUT")
        self._allow(evidence, "history", self._scope(object_id))
        self.get(evidence, object_id)
        with self._repository.transaction(readonly=True) as store:
            rows, more = self._page(evidence, store.history(object_id, after), limit, lambda row: True)
        self._allow(evidence, "history", self._scope(object_id))
        return rows, rows[-1].revision if more else None

    def validate(self, evidence, object_id, definition):
        return self._validate(evidence, object_id, definition, "validate")[1]

    def authorize_submission(self, evidence, object_id, definition, *, editing):
        return self._validate(evidence, object_id, definition, "edit" if editing else "create")[1]

    def _validate(self, evidence, object_id, definition, action):
        self._allow(evidence, action, self._scope(object_id))
        try:
            model = DEFINITIONS[self._kind]
            if type(definition) is not model:
                raise ValueError
            definition = model.model_validate(definition)
            digest = fingerprint(self._kind, definition)
        except ValueError:
            raise B3Error("INVALID_DEFINITION") from None
        self._allow(evidence, action, self._scope(object_id), self._domain(definition.domain))
        for target in dict.fromkeys(use.target for use in definition.references):
            self._references.check(evidence, target)
        for use in definition.references:
            if use.basis:
                self._references.check_condition(evidence, use.basis)
        return definition, digest

    def create(self, evidence, object_id, definition):
        return self._write(evidence, object_id, definition, None)

    def edit(self, evidence, object_id, definition, *, expected_revision):
        if not _revision(expected_revision) or expected_revision >= 2**63 - 1:
            raise B3Error("INVALID_REVISION")
        return self._write(evidence, object_id, definition, expected_revision)

    def _write(self, evidence, object_id, definition, expected):
        action = "create" if expected is None else "edit"
        definition, digest = self._validate(evidence, object_id, definition, action)
        candidate = snapshot(self._kind, object_id, (expected or 0) + 1, digest, definition)

        def current(store):
            row = store.get(object_id)
            if row is not None:
                self._allow(evidence, action, self._scope(object_id), self._domain(row.definition.domain))
            return row

        def replay(store, row):
            if row is not None and expected is None and row.revision != 1:
                row = store.get(object_id, 1)
            if row is not None and (row.revision, row.digest) == (candidate.revision, candidate.digest):
                self._visible(evidence, row)
                return row
            raise B3Error("WRITE_CONFLICT")

        try:
            with self._repository.transaction() as store:
                row = current(store)
                if (row.revision if row else None) != expected:
                    return replay(store, row)
                store.append(candidate)
                return candidate
        except B3Error as error:
            if error.code != "WRITE_CONFLICT":
                raise
            with self._repository.transaction(readonly=True) as store:
                return replay(store, current(store))


class B32Service(CategoryService):
    def __init__(self, repository, *, access, references):
        super().__init__("B3.2", repository, access=access, references=references)
