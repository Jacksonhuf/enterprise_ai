"""Maintain B2 professional objects independently of A1 identity and A6 lifecycle."""

from cognitive_platform.domains.g_governance.access_control import AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .b1_model import B1Error, token
from .b2_model import B1Reference, B2Error, DEFINITIONS, Key, Snapshot, Term, fingerprint
from .b2_validation import expression_references, validate_expression
from .search_content import ContentSection, ProfessionalContent


_LIMIT = 32
_SECTIONS = {
    "TERM": (("aliases", "ALIAS"),),
    "METRIC": (("population", "POPULATION"), ("time_basis", "TIME_BASIS"), ("dimensions", "DIMENSION"),
               ("conditions", "CONDITION"), ("unit", "UNIT"), ("formula", "FORMULA")),
    "RULE": (("applicability", "APPLICABILITY"), ("decision", "CONDITION"), ("outcomes", "OUTCOME"),
             ("source_note", "SOURCE")),
}


def _key(key):
    if type(key) is not Key or key.kind not in DEFINITIONS or not token(key.object_id):
        raise AuthorizationDenied()
    return key.scope()


def _revision(number):
    return type(number) is int and 1 <= number < 2**63


class B2Service:
    def __init__(self, repository, *, access, semantic=None):
        self._repository, self._access, self._semantic = repository, access, semantic

    def _allow(self, evidence, action, *scopes):
        self._access.authorize(evidence, AccessRequest(f"b2.{action}", "b2.definition", frozenset(scopes)))

    def _read(self, evidence, key, revision=None):
        scope = _key(key)
        scopes = (scope,)
        if revision is not None:
            if not _revision(revision):
                raise AuthorizationDenied()
            scopes += (f"{scope}/version/{revision}",)
        self._allow(evidence, "read", *scopes)

    def get(self, evidence, key, *, revision=None):
        self._read(evidence, key, revision)
        with self._repository.transaction(readonly=True) as store:
            snapshot = store.get(key, revision)
        if snapshot is None:
            raise AuthorizationDenied()
        self._allow(evidence, "read", f"b2/domain/{snapshot.definition.domain}")
        self._read(evidence, key, snapshot.revision)
        return snapshot

    def list(self, evidence, kind, domains, *, text=None, after=None, limit=_LIMIT):
        if (type(kind) is not str or kind not in DEFINITIONS or type(domains) is not tuple or not 1 <= len(domains) <= _LIMIT
                or not all(token(domain) for domain in domains)
                or type(limit) is not int or not 1 <= limit <= _LIMIT
                or after is not None and not token(after)
                or text is not None and (kind != "TERM" or type(text) is not str or not 1 <= len(text.strip()) <= 160)):
            raise B2Error("INVALID_INPUT")
        domain_scopes = tuple(f"b2/domain/{domain}" for domain in domains)
        self._allow(evidence, "list", f"b2/list/{kind.lower()}", *domain_scopes)
        query = text.strip().casefold() if text is not None else None
        matches = []
        with self._repository.transaction(readonly=True) as store:
            for snapshot in store.current(kind, tuple(dict.fromkeys(domains)), after):
                try:
                    self._visible(evidence, snapshot)
                except AuthorizationDenied:
                    continue
                content = snapshot.definition
                if query is None or any(query in value.casefold() for value in (content.name, *content.aliases)):
                    matches.append(snapshot)
                    if len(matches) > limit:
                        break
        self._allow(evidence, "list", f"b2/list/{kind.lower()}", *domain_scopes)
        # If the final check drops a candidate, the page may shorten but never exposes its ID.
        visible = []
        for snapshot in matches:
            try:
                self._visible(evidence, snapshot)
            except AuthorizationDenied:
                continue
            visible.append(snapshot)
        page = tuple(visible[:limit])
        return page, page[-1].key.object_id if len(visible) > limit else None

    def search_terms(self, evidence, domains, *, text, after=None, limit=_LIMIT):
        if type(text) is not str:
            raise B2Error("INVALID_INPUT")
        snapshots, cursor = self.list(evidence, "TERM", domains, text=text, after=after, limit=limit)
        query = text.strip().casefold()
        items = []
        for row in snapshots:
            term = row.definition
            names = ("name",) if query in term.name.casefold() else ()
            aliases = ("aliases",) if any(query in value.casefold() for value in term.aliases) else ()
            items.append({"key": row.key, "version": row.revision, "name": term.name, "domain": term.domain,
                          "definition_excerpt": term.definition[:240], "matched_fields": names + aliases})
        return tuple(items), cursor

    def _visible(self, evidence, snapshot):
        self._read(evidence, snapshot.key, snapshot.revision)
        self._allow(evidence, "read", f"b2/domain/{snapshot.definition.domain}")

    def _conflicts(self, evidence, store, key, term):
        names = {value.casefold() for value in (term.name, *term.aliases)}
        for candidate in store.current("TERM", (), None):
            if candidate.key == key:
                continue
            other = candidate.definition
            if (other.name.casefold() == term.name.casefold()
                    or other.domain == term.domain
                    and not names.isdisjoint(value.casefold() for value in (other.name, *other.aliases))):
                try:
                    self._visible(evidence, candidate)
                except AuthorizationDenied:
                    continue
                yield candidate

    def term_conflicts(self, evidence, key, term):
        term = self._input(evidence, key, term, "check_conflicts")
        if type(term) is not Term:
            raise B2Error("INVALID_INPUT")
        with self._repository.transaction(readonly=True) as store:
            return tuple((item.key, item.definition.name, item.definition.domain)
                         for item in self._conflicts(evidence, store, key, term))

    def _input(self, evidence, key, definition, action):
        scope = _key(key)
        self._allow(evidence, action, scope)
        model = DEFINITIONS[key.kind]
        try:
            if type(definition) is not model:
                raise ValueError
            definition = model.model_validate(definition)
        except ValueError:
            raise B2Error("INVALID_DEFINITION") from None
        self._allow(evidence, action, scope, f"b2/domain/{definition.domain}")
        return definition

    def _references(self, evidence, definition):
        resolved = {}

        def semantic(ref):
            if ref not in resolved:
                try:
                    if self._semantic is None:
                        raise AuthorizationDenied()
                    resolved[ref] = self._semantic.unit(evidence, ref)
                except (AuthorizationDenied, B1Error):
                    raise B2Error("REFERENCE_UNAVAILABLE") from None
            return resolved[ref]

        for ref in definition.references:
            if type(ref) is B1Reference:
                semantic(ref)
            else:
                try:
                    target = self.get(evidence, ref.key(), revision=ref.revision)
                except AuthorizationDenied:
                    raise B2Error("REFERENCE_UNAVAILABLE") from None
                if target.digest != ref.digest:
                    raise B2Error("REFERENCE_UNAVAILABLE")
        expression = getattr(definition, "expression", None)
        if expression is not None:
            validate_expression(expression, semantic)

    def dependencies(self, evidence, key, revision):
        """Read stored dependency selectors. Consumers verify target permissions and effectivity."""
        definition = self.get(evidence, key, revision=revision).definition
        expression = getattr(definition, "expression", None)
        return tuple(dict.fromkeys((*definition.references, *expression_references(expression))))

    def create(self, evidence, key, definition, *, confirm_conflicts=False):
        return self._write(evidence, key, definition, None, confirm_conflicts)

    def edit(self, evidence, key, definition, *, expected_revision, confirm_conflicts=False):
        if not _revision(expected_revision) or expected_revision == 2**63 - 1:
            raise B2Error("INVALID_REVISION")
        return self._write(evidence, key, definition, expected_revision, confirm_conflicts)

    def _write(self, evidence, key, definition, expected, confirmed):
        action = "create" if expected is None else "edit"
        definition = self._input(evidence, key, definition, action)
        if type(confirmed) is not bool:
            raise B2Error("INVALID_INPUT")
        if any(type(ref) is not B1Reference and ref.key() == key for ref in definition.references):
            raise B2Error("INVALID_REFERENCE")
        self._references(evidence, definition)
        digest = fingerprint(definition)
        scope = key.scope()
        with self._repository.transaction() as store:
            if type(definition) is Term:
                store.lock_terms()
            current = store.get(key, lock=True)
            if current is not None:
                self._allow(evidence, action, scope, f"b2/domain/{current.definition.domain}")
            if expected is None and current is not None:
                first = store.get(key, 1)
                if first.digest == digest:
                    self._visible(evidence, first)
                    return first
                raise B2Error("WRITE_CONFLICT")
            if expected is not None and (current is None or current.revision != expected):
                raise B2Error("WRITE_CONFLICT")
            if type(definition) is Term and next(self._conflicts(evidence, store, key, definition), None) is not None:
                if not confirmed:
                    raise B2Error("TERM_CONFLICT")
                self._allow(evidence, "confirm_conflicts", scope, f"b2/domain/{definition.domain}")
            self._allow(evidence, action, scope, f"b2/domain/{definition.domain}")
            snapshot = Snapshot(key, (expected or 0) + 1, digest, definition)
            store.append(snapshot)
            return snapshot

    def content(self, evidence, key, revision):
        row = self.get(evidence, key, revision=revision)
        values = row.definition
        sections = [ContentSection("NAME", values.name, f"B2/{key.kind}.name"),
                    ContentSection("DEFINITION", values.definition, f"B2/{key.kind}.definition")]
        for field, kind in _SECTIONS[key.kind]:
            value = getattr(values, field)
            sections.extend(ContentSection(kind, item, f"B2/{key.kind}.{field}")
                            for item in (value if type(value) is tuple else (value,)) if item)
        return ProfessionalContent(f"B2.{key.kind}", key.object_id, str(row.revision), row.digest, values.domain,
                                   tuple(sections))
