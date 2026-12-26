from hashlib import sha256
import re

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .b1_browser import Browse, model_view
from .b1_comparison import compare_entity_values, compare_structure
from .b1_model import B1Error, Limits, Member, Model, Version, level, package, token
from .b1_rdf import inspect_version, validation_levels
from .b1_references import Candidates, ValidateReference, reference_view


class _VerifiedIdentity:
    def __init__(self, provider):
        self.provider = provider
        self.context = None

    def authenticate(self, evidence):
        self.context = self.provider.authenticate(evidence)
        return self.context


def _text(value, maximum, optional=False):
    if not isinstance(value, str) or len(value) > maximum or (not optional and not value.strip()):
        raise B1Error("INVALID_INPUT")
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise B1Error("INVALID_INPUT") from None
    return value.strip()


def _iri(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*:[^\s\x00-\x1f]+", value):
        raise B1Error("INVALID_IRI")
    try:
        valid = len(value.encode("utf-8")) <= 1024
    except UnicodeError:
        valid = False
    if not valid:
        raise B1Error("INVALID_IRI")
    return value


class B1Service:
    def __init__(self, repository, *, identity_provider=None, policy_provider=None, limits=Limits(), approved_shapes=None):
        if type(limits) is not Limits:
            raise B1Error("INVALID_LIMITS")
        self._repository = repository
        self._identity_provider = identity_provider
        self._policy_provider = policy_provider
        self._limits = limits
        self._shapes = dict(approved_shapes or {})
        for key, shape in self._shapes.items():
            if (type(key) is not Version or not key.valid() or type(shape) is not bytes
                    or not 0 < len(shape) <= limits.member_bytes):
                raise B1Error("INVALID_APPROVED_SHAPE")

    def _authorize(self, evidence, action, kind, selectors):
        selector_type = {"model": Model, "version": Version}[kind]
        if (type(selectors) not in (tuple, list) or not 1 <= len(selectors) <= 32
                or not all(type(key) is selector_type and key.valid() for key in selectors)):
            raise AuthorizationDenied()
        identity = _VerifiedIdentity(self._identity_provider) if self._identity_provider is not None else None
        requested = AccessRequest(f"b1.{action}", f"b1.{kind}", frozenset(key.scope() for key in selectors))
        AccessControl(identity, self._policy_provider).authorize(evidence, requested)
        return identity.context

    @staticmethod
    def _selectors(keys):
        if type(keys) not in (list, tuple):
            raise AuthorizationDenied()
        return tuple(keys)

    @staticmethod
    def _cross_domain(keys, domain):
        if any(key.model.domain == domain for key in keys):
            raise B1Error("TARGET_MUST_BE_CROSS_DOMAIN")

    @staticmethod
    def _require(value):
        if value is None:
            raise B1Error("NOT_FOUND")
        return value

    @staticmethod
    def _id(store, key, lock=False):
        return B1Service._require(store.version(key, lock=lock))["id"]

    @staticmethod
    def _ids(store, keys):
        return {row["id"]: key for key in keys if (row := store.version(key)) is not None}

    def register(self, evidence, key, label):
        self._authorize(evidence, "register", "model", (key,))
        with self._repository.transaction() as store:
            return store.register(key, _text(label, 160))

    def catalog(self, evidence, models):
        models = self._selectors(models)
        self._authorize(evidence, "read", "model", models)
        with self._repository.transaction() as store:
            return [row for key in dict.fromkeys(models) if (row := store.model(key)) is not None]

    def discover_models(self, evidence, candidates, *, query="", after=""):
        if (type(candidates) not in (tuple, list) or len(candidates) > 256
                or any(type(key) is not Model or not key.valid() for key in candidates)):
            raise B1Error("UNAVAILABLE")
        if after and not token(after):
            raise B1Error("INVALID_INPUT")
        needle = _text(query, 160, optional=True).casefold()
        allowed = []
        for key in sorted(set(candidates), key=lambda item: (item.domain, item.model)):
            if key.domain <= after:
                continue
            try:
                self._authorize(evidence, "read", "model", (key,))
                self._authorize(evidence, "list_versions", "model", (key,))
            except AuthorizationDenied:
                continue
            allowed.append(key)
        items = []
        if allowed:
            with self._repository.transaction() as store:
                for key in allowed:
                    row = store.model(key)
                    if row is None or not any(needle in value.casefold() for value in (key.domain, key.model, row["label"])):
                        continue
                    items.append({"domain": key.domain, "model": key.model, "name": row["label"]})
                    if len(items) == 21:
                        break
        return {"items": items[:20], "next_after": items[19]["domain"] if len(items) > 20 else None}

    def list_versions(self, evidence, key, *, after=""):
        self._authorize(evidence, "list_versions", "model", (key,))
        if after and not Version(key, after).valid():
            raise B1Error("INVALID_INPUT")
        limit = 20
        with self._repository.transaction() as store:
            model = self._require(store.model(key))
            versions = store.list_versions(key, after, limit + 1)
        return {"name": model["label"], "versions": versions[:limit],
                "next_after": versions[limit - 1] if len(versions) > limit else None}

    def import_package(self, evidence, key, members, *, targets=()):
        targets = self._selectors(targets)
        identity = self._authorize(evidence, "import", "version", (key,))
        if targets and self._authorize(evidence, "read", "version", targets) != identity:
            raise AuthorizationDenied()
        self._cross_domain(targets, key.model.domain)
        shape = self._shapes.get(key)
        try:
            members, digest, package_level = package(members, self._limits)
        except B1Error as error:
            raise B1Error(error.code, validation_levels(error.validation[0], shape=shape)) from None
        with self._repository.transaction() as store:
            self._require(store.model(key.model, lock=True))
            existing = store.version(key, lock=True)
            if existing is not None:
                if existing["digest"] != digest:
                    conflict = level(1, "FAILED", "B1/1", package_level["started"], "VERSION_CONFLICT")
                    raise B1Error("VERSION_CONFLICT", validation_levels(conflict, shape=shape))
                return {"key": key, "created": False, "digest": digest, "validation": existing["validation"]}
            validation, index = inspect_version(key, members, package_level, self._limits, shape)
            target_ids = self._ids(store, targets) if index["external"] else {}
            stored_id = store.insert_package(key, digest, members, validation, index)
            for source, relation, target in index["external"]:
                candidates = store.object_versions(tuple(target_ids), target)
                store.insert_reference(stored_id, source, relation, target, candidates)
            return {"key": key, "created": True, "digest": digest, "validation": validation}

    def read_package(self, evidence, key):
        self._authorize(evidence, "read", "version", (key,))
        with self._repository.transaction() as store:
            row = self._require(store.version(key))
            stored_id = row.pop("id")
            return {"key": key, "technical_status": "CANDIDATE", **row, "members": store.members(stored_id),
                    "reviews": store.reviews(stored_id)}

    def version_summary(self, evidence, key):
        """Read a package manifest without transferring TTL bytes or reviewer identities."""
        self._authorize(evidence, "read", "version", (key,))
        with self._repository.transaction() as store:
            row = self._require(store.version(key))
            reviews = store.reviews(row["id"])
            return dict(digest=row["digest"], technical_status="CANDIDATE", validation=row["validation"],
                        members=store.manifest(row["id"]), review_revision=reviews[-1]["revision"] if reviews else 0,
                        review_outcome=reviews[-1]["outcome"] if reviews else None)

    def _verified_members(self, store, row):
        stored = store.members(row["id"])
        members, digest, level = package([Member(name, raw) for name, raw, _ in stored], self._limits)
        if digest != row["digest"] or any(m.digest != src[2] for m, src in zip(members, stored, strict=True)):
            raise B1Error("SOURCE_INTEGRITY_ERROR")
        return members, digest, level

    def verify_package(self, evidence, key):
        self._authorize(evidence, "read", "version", (key,))
        with self._repository.transaction() as store:
            row = self._require(store.version(key))
            return self._verified_members(store, row)[1]

    def rebuild_index(self, evidence, key):
        self._authorize(evidence, "rebuild", "version", (key,))
        with self._repository.transaction() as store:
            row = self._require(store.version(key, lock=True))
            members, _, package_level = self._verified_members(store, row)
            _, index = inspect_version(key, members, package_level, self._limits)
            store.rebuild(row["id"], index)

    def browse(self, evidence, key):
        self._authorize(evidence, "read", "version", (key,))
        with self._repository.transaction() as store:
            return store.browse(self._id(store, key))

    def browse_model(self, evidence, request):
        """Authorize the complete set before opening one consistent version snapshot."""
        if type(request) is not Browse:
            raise B1Error("INVALID_REQUEST")
        selectors = (request, *request.peers)
        keys = tuple(s.key() for s in selectors)
        self._authorize(evidence, "read", "version", keys)
        self._cross_domain(keys[1:], request.domain)
        with self._repository.transaction() as store:
            rows = [self._require(store.version(key)) for key in keys]
            if any(row["digest"] != sel.digest for row, sel in zip(rows, selectors, strict=True)):
                raise B1Error("VERSION_CONFLICT")
            peers = {row["id"]: sel.model_dump() for row, sel in zip(rows[1:], request.peers, strict=True)}
            return model_view(store, rows[0]["id"], request, peers)

    def references(self, evidence, request, *, visible, effective):
        """Resolve only explicit versions and their immutable import-time bindings."""
        if type(request) not in (Candidates, ValidateReference):
            raise B1Error("INVALID_REQUEST")
        selectors = (request.package(), *request.peers)
        keys = tuple(s.key() for s in selectors)
        self._authorize(evidence, "read", "version", keys)
        before = effective(selectors)
        with self._repository.transaction() as store:
            rows = [self._require(store.version(key)) for key in keys]
            packages = {row["id"]: sel for row, sel in zip(rows, selectors, strict=True)}
            entities, bindings = {}, {}
            for row in rows:
                uid = row["id"]
                if row["digest"] != packages[uid].digest:
                    raise B1Error("VERSION_CONFLICT")
                items = store.browse(uid)["entities"]
                if any("functional" not in item and ("DATATYPE_PROPERTY" in item["kinds"]
                       or "OBJECT_PROPERTY" in item["kinds"]) for item in items):
                    # Pre-P2-3 index. Re-read verified TTL in the bounded worker without writing it back.
                    members, _, level = self._verified_members(store, row)
                    _, index = inspect_version(packages[uid].key(), members, level, self._limits)
                    items = index["entities"]
                entities[uid] = {item["iri"]: item for item in items if not item["external_placeholder"]}
                others = tuple(k for k in packages if k != uid)
                for edge in store.outgoing(uid, others) if others else ():
                    if edge["status"] == "RESOLVED" and edge["bound_id"] in others:
                        bindings[uid, edge["source_iri"], edge["relation_iri"], edge["target_iri"]] = edge["bound_id"]
        result = reference_view(request, packages, entities, bindings, visible)
        if effective(selectors) != before:
            raise B1Error("VERSION_CONFLICT")
        return result

    def compare_versions(self, evidence, baseline, target, *, offset=0, iri=None, action="", query="", change_type="", export_batch=False):
        self._authorize(evidence, "read", "version", (baseline, target))
        if baseline.model != target.model or baseline == target:
            raise B1Error("INVALID_INPUT")
        if type(offset) is not int or not 0 <= offset <= 100_000:
            raise B1Error("INVALID_INPUT")
        if action not in ("", "ADDED", "REMOVED", "CHANGED") or change_type not in ("", "ENTITY", "RELATION"):
            raise B1Error("INVALID_INPUT")
        query = _text(query, 160, optional=True)
        if iri is not None:
            if offset or action or query or change_type or export_batch:
                raise B1Error("INVALID_INPUT")
            iri = _iri(iri)
        with self._repository.transaction() as store:
            before = self._require(store.version(baseline))
            after = self._require(store.version(target))
            if iri is not None:
                old = self._require(store.browse_entity(before["id"], iri))
                new = self._require(store.browse_entity(after["id"], iri))
                return {"iri": iri, "fields": compare_entity_values(old, new)}
            before_graph = store.browse(before["id"])
            after_graph = store.browse(after["id"])
        return {"baseline_digest": before["digest"], "target_digest": after["digest"],
                **compare_structure(before_graph, after_graph, offset=offset, action=action, query=query,
                                    change_type=change_type, export_batch=export_batch)}

    def browse_page(self, evidence, key, *, after="", limit=20):
        self._authorize(evidence, "read", "version", (key,))
        if after:
            _iri(after)
        if type(limit) is not int or not 1 <= limit <= 20:
            raise B1Error("INVALID_INPUT")
        with self._repository.transaction() as store:
            version = self._require(store.version(key))
            entities = store.browse_page(version["id"], after, limit + 1)
            return {"digest": version["digest"], "validation": version["validation"],
                    "entities": entities[:limit], "next_after": entities[limit - 1]["iri"] if len(entities) > limit else None}

    def browse_entity(self, evidence, key, iri):
        self._authorize(evidence, "read", "version", (key,))
        with self._repository.transaction() as store:
            return self._require(store.browse_entity(self._id(store, key), _iri(iri)))

    def read_search_index(self, evidence, key, digest, *, iri=None):
        self._authorize(evidence, "read", "version", (key,))
        if iri is not None:
            iri = _iri(iri)
        with self._repository.transaction() as store:
            version = self._require(store.version(key))
            if version["digest"] != digest:
                raise AuthorizationDenied()
            return store.search_index(version["id"], iri)

    def annotate(self, evidence, key, iri, name, aliases, description):
        self._authorize(evidence, "annotate", "version", (key,))
        iri = _iri(iri)
        if type(aliases) not in (list, tuple) or len(aliases) > 32:
            raise B1Error("INVALID_INPUT")
        aliases = list(dict.fromkeys(_text(alias, 160) for alias in aliases))
        data = {"name": _text(name, 160), "aliases": aliases, "description": _text(description, 2000, optional=True)}
        with self._repository.transaction() as store:
            return store.annotate(self._id(store, key, lock=True), iri, data)

    def annotation_history(self, evidence, key, iri):
        self._authorize(evidence, "read", "version", (key,))
        with self._repository.transaction() as store:
            return store.annotation_history(self._id(store, key), _iri(iri))

    def search(self, evidence, versions, *, text=None, iri=None):
        versions = self._selectors(versions)
        self._authorize(evidence, "read", "version", versions)
        if (text is None) == (iri is None):
            raise B1Error("INVALID_SEARCH")
        query = _iri(iri) if iri is not None else _text(text, 160).casefold()
        with self._repository.transaction() as store:
            permitted = self._ids(store, versions)
            return [{"key": permitted[row.pop("version_id")], **row}
                    for row in store.search(tuple(permitted), query, exact=iri is not None)]

    def outgoing(self, evidence, source, *, targets=()):
        targets = self._selectors(targets)
        self._authorize(evidence, "read", "version", (source, *targets))
        self._cross_domain(targets, source.model.domain)
        with self._repository.transaction() as store:
            permitted = self._ids(store, targets)
            return [{"source": source, "target": permitted.get(row.pop("bound_id")), **row}
                    for row in store.outgoing(self._id(store, source), tuple(permitted))]

    def incoming(self, evidence, target, iri, *, sources):
        sources = self._selectors(sources)
        self._authorize(evidence, "read", "version", (target, *sources))
        if not sources:
            raise AuthorizationDenied()
        self._cross_domain(sources, target.model.domain)
        with self._repository.transaction() as store:
            permitted = self._ids(store, sources)
            return [{"source": permitted[row.pop("source_version_id")], "target": target, **row}
                    for row in store.incoming(self._id(store, target), _iri(iri), tuple(permitted))]

    def record_review(self, evidence, key, outcome, *, expected_revision=None, expected_digest=None):
        identity = self._authorize(evidence, "review", "version", (key,))
        if outcome not in ("APPROVED", "REJECTED", "CHANGES_REQUESTED"):
            raise B1Error("INVALID_REVIEW")
        actors = {principal.kind.value: sha256(principal.subject.encode("utf-8")).hexdigest()
                  for principal in (identity.user, identity.client) if principal is not None}
        with self._repository.transaction() as store:
            row = self._require(store.version(key, lock=True))
            if expected_digest is not None and row["digest"] != expected_digest:
                raise B1Error("VERSION_CONFLICT")
            if expected_revision is not None:
                self._verified_members(store, row)
                reviews = store.reviews(row["id"])
                # A retry of this exact decision by the same verified actor cannot append another review.
                if (reviews and reviews[-1]["revision"] == expected_revision + 1
                        and reviews[-1]["outcome"] == outcome
                        and store.review_actors(row["id"], expected_revision + 1) == actors):
                    return {"revision": expected_revision + 1, "outcome": outcome,
                            "reviewed_at": reviews[-1]["created_at"].isoformat()}
                if (reviews[-1]["revision"] if reviews else 0) != expected_revision:
                    raise B1Error("REVISION_CONFLICT")
            result = store.review(row["id"], outcome, actors)
            if expected_revision is not None:
                latest = store.reviews(row["id"])[-1]
                return dict(revision=latest["revision"], outcome=outcome, reviewed_at=latest["created_at"].isoformat())
            return result
