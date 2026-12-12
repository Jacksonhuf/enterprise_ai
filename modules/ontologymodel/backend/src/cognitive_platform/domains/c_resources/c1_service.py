"""Internal application service for C1 professional metadata."""

from datetime import UTC, datetime
from hashlib import sha256
import json

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .c1_model import C1Error, DataResource, DataSource, Derivative, Relational, text, valid_id
from .c1_structure import NativeRelation, RelationObservation, RelationReadiness

_SOURCE_KIND = {
    "RELATIONAL": "MYSQL",
    "GRAPH": "NEO4J",
    "DOCUMENT": "DOCUMENT",
    "CHUNK": "DOCUMENT",
    "VECTOR": "DOCUMENT",
    "INDEX": "DOCUMENT",
}


def _selectors(ids, *, optional=False):
    if (type(ids) not in (tuple, list) or len(ids) > 32
            or not all(valid_id(item) for item in ids) or (not ids and not optional)):
        raise AuthorizationDenied()
    return tuple(dict.fromkeys(ids))


def _revision(value):
    if type(value) is not int or not 0 < value < 2**64 - 1:
        raise C1Error("INVALID_INPUT")


def _detail(rows):
    if not rows:
        raise C1Error("NOT_FOUND")
    return rows[0]


class _DelegatedIdentity:
    def __init__(self, provider):
        self._provider = provider

    def authenticate(self, evidence):
        context = self._provider.authenticate(evidence) if self._provider is not None else None
        return context if isinstance(context, SecurityContext) and context.mode is CallMode.DELEGATED else None


class C1Service:
    def __init__(self, repository, *, identity_provider=None, policy_provider=None, relation_reader=None):
        self._repository = repository
        self._access = AccessControl(identity_provider, policy_provider)
        self._structure_access = AccessControl(_DelegatedIdentity(identity_provider), policy_provider)
        self._relation_reader = relation_reader

    def _authorize(self, evidence, action, *, sources=(), resources=()):
        scope = frozenset([*(f"c1/source/{key}" for key in sources),
                           *(f"c1/resource/{key}" for key in resources)])
        self._access.authorize(evidence, AccessRequest(f"c1.{action}", "c1.metadata", scope))

    def register_source(self, evidence, source):
        if type(source) is not DataSource:
            raise C1Error("INVALID_INPUT")
        self._authorize(evidence, "register", sources=_selectors((source.source_id,)))
        source.validate()
        with self._repository.transaction() as store:
            store.insert_source(source)
        return 1

    def update_source(self, evidence, source, *, expected_revision):
        if type(source) is not DataSource:
            raise C1Error("INVALID_INPUT")
        self._authorize(evidence, "update", sources=_selectors((source.source_id,)))
        source.validate()
        _revision(expected_revision)
        with self._repository.transaction() as store:
            previous_kind = store.source_kind(source.source_id)
            if previous_kind is None:
                raise C1Error("NOT_FOUND")
            if previous_kind != source.kind:
                raise C1Error("IMMUTABLE_KIND")
            if not store.update_source(source, expected_revision):
                raise C1Error("WRITE_CONFLICT")
        return expected_revision + 1

    def list_sources(self, evidence, source_ids, *, query=None):
        keys = _selectors(source_ids)
        self._authorize(evidence, "read", sources=keys)
        text(query, 160, optional=True)
        with self._repository.transaction(readonly=True) as store:
            return store.list_sources(keys, query)

    def get_source(self, evidence, source_id):
        return _detail(self.list_sources(evidence, (source_id,)))

    def _authorize_resource_write(self, evidence, action, resource):
        if type(resource) is not DataResource:
            raise C1Error("INVALID_INPUT")
        resource.validate()
        related = [origin.resource_id for origin in resource.origins]
        if type(resource.location) is Derivative:
            related.append(resource.location.document_id)
        self._authorize(evidence, action, sources=(resource.source_id,),
                        resources=(resource.resource_id, *related))
        return tuple(dict.fromkeys(related))

    @staticmethod
    def _check_associations(store, resource, kinds, related):
        if store.source_kind(resource.source_id) != _SOURCE_KIND[resource.kind]:
            raise C1Error("INVALID_ASSOCIATION")
        if not all(key in kinds for key in related):
            raise C1Error("INVALID_ASSOCIATION")
        if type(resource.location) is Derivative and kinds[resource.location.document_id] != "DOCUMENT":
            raise C1Error("INVALID_ASSOCIATION")

    def register_resource(self, evidence, resource):
        related = self._authorize_resource_write(evidence, "register", resource)
        with self._repository.transaction() as store:
            self._check_associations(store, resource, store.resource_kinds(related), related)
            store.insert_resource(resource)
        return 1

    def update_resource(self, evidence, resource, *, expected_revision):
        related = self._authorize_resource_write(evidence, "update", resource)
        _revision(expected_revision)
        with self._repository.transaction() as store:
            kinds = store.resource_kinds((resource.resource_id, *related))
            previous_kind = kinds.get(resource.resource_id)
            if previous_kind is None:
                raise C1Error("NOT_FOUND")
            if previous_kind != resource.kind:
                raise C1Error("IMMUTABLE_KIND")
            self._check_associations(store, resource, kinds, related)
            if not store.update_resource(resource, expected_revision):
                raise C1Error("WRITE_CONFLICT")
        return expected_revision + 1

    def list_resources(self, evidence, resource_ids, *, source_ids=(), related_ids=(),
                       kind=None, mode=None, document_id=None, query=None):
        return self._read_resources(evidence, resource_ids, source_ids, related_ids, kind=kind, mode=mode,
                                    document_id=document_id, query=query, catalog=True)

    def get_resource(self, evidence, resource_id, *, source_ids=(), related_ids=()):
        return _detail(self._read_resources(
            evidence, (resource_id,), source_ids, related_ids, catalog=False,
        ))

    def describe_resource(self, evidence, resource_id):
        """Supply authorized resource metadata without physical locators or connection details."""
        row = self.get_resource(evidence, resource_id)
        if row["kind"] not in ("RELATIONAL", "GRAPH", "DOCUMENT"):
            raise AuthorizationDenied()
        return {key: row[key] for key in ("resource_id", "kind", "title", "supply_mode", "revision")}

    def read_relation_structure(self, evidence, *, source_id, source_revision, resource_id, revision):
        """Read precise metadata for candidate inspection without granting runtime access."""
        return self._observe_relation(evidence, source_id, source_revision, resource_id, revision, probe=False)

    def relation_readiness(self, evidence, *, source_id, source_revision, resource_id, revision):
        """Recheck availability on every call. This conveys no data or query grant."""
        return self._observe_relation(evidence, source_id, source_revision, resource_id, revision, probe=True)

    def _observe_relation(self, evidence, source_id, source_revision, resource_id, revision, *, probe):
        sources = _selectors((source_id,))
        resources = _selectors((resource_id,))
        _revision(source_revision)
        _revision(revision)
        source_scope, resource_scope = f"c1/source/{source_id}", f"c1/resource/{resource_id}"
        request = AccessRequest("c1.structure.read", "c1.metadata", frozenset((
            source_scope, resource_scope, f"{source_scope}/revision/{source_revision}",
            f"{resource_scope}/revision/{revision}",
        )))
        read = AccessRequest("c1.read", "c1.metadata", frozenset((source_scope, resource_scope)))

        def authorize():
            self._structure_access.authorize(evidence, request)
            self._structure_access.authorize(evidence, read)

        def binding():
            authorize()
            with self._repository.transaction(readonly=True) as store:
                source = _detail(store.list_sources(sources, None))
                resource = _detail(store.list_resources(resources, sources, kind=None, mode=None, document_id=None,
                                                        query=None, primary_only=False))
            if (source["source_id"], source["revision"], source["kind"], resource["resource_id"],
                resource["revision"], resource["source_id"], resource["kind"]) != (
                source_id, source_revision, "MYSQL", resource_id, revision, source_id, "RELATIONAL"
            ):
                raise C1Error("STRUCTURE_UNAVAILABLE")
            return source, resource

        try:
            source, resource = binding()
            registered = DataSource(**{key: source[key] for key in (
                "source_id", "kind", "title", "host", "port", "credential_ref",
            )})
            registered.validate()
            physical = resource["location"]
            location = Relational(database=physical["database"], schema=physical.get("schema"),
                                  object_name=physical["object_name"], object_type=physical["object_type"],
                                  supply_mode=resource["supply_mode"])
            location.validate()
            if (not registered.credential_ref or location.schema not in (None, location.database)
                    or self._relation_reader is None):
                raise C1Error("STRUCTURE_UNAVAILABLE")
            read_native = self._relation_reader.read_available if probe else self._relation_reader.read
            native = read_native(registered, location)
            observed_at = datetime.now(UTC)
            if not isinstance(native, NativeRelation) or not native.columns or binding() != (source, resource):
                raise C1Error("STRUCTURE_UNAVAILABLE")
            authorize()
        except AuthorizationDenied:
            raise
        except Exception:
            raise C1Error("STRUCTURE_UNAVAILABLE") from None
        observation = RelationObservation(source_id, source_revision, resource_id, revision,
                                          location.database, location.object_name, native, observed_at)
        if not probe:
            return observation
        target = (source_id, source_revision, registered.host, registered.port, registered.credential_ref,
                  resource_id, revision, location.database, location.object_name, location.object_type,
                  location.supply_mode, native.digest)
        return RelationReadiness(observation, "c1.mysql." + sha256(json.dumps(target).encode()).hexdigest())

    def _read_resources(self, evidence, resource_ids, source_ids, related_ids, *,
                        catalog, kind=None, mode=None, document_id=None, query=None):
        resource_ids = _selectors(resource_ids)
        source_ids = _selectors(source_ids, optional=True)
        related_ids = _selectors(related_ids, optional=True)
        if document_id is not None:
            related_ids += _selectors((document_id,))
        visible_ids = tuple(dict.fromkeys((*resource_ids, *related_ids)))
        self._authorize(evidence, "read", sources=source_ids, resources=visible_ids)
        if kind is not None and (not isinstance(kind, str) or kind not in _SOURCE_KIND):
            raise C1Error("INVALID_INPUT")
        if mode not in (None, "HELD", "REFERENCED"):
            raise C1Error("INVALID_INPUT")
        text(query, 160, optional=True)
        with self._repository.transaction(readonly=True) as store:
            rows = store.list_resources(
                resource_ids, source_ids, kind=kind, mode=mode, document_id=document_id, query=query,
                primary_only=catalog and kind is None and document_id is None,
            )
            origin_rows = store.list_origins(tuple(row["resource_id"] for row in rows), visible_ids)
        by_resource = {row["resource_id"]: [] for row in rows}
        for origin in origin_rows:
            by_resource[origin["resource_id"]].append({
                "resource_id": origin["origin_resource_id"], "batch_id": origin["batch_id"],
            })
        for row in rows:
            if row["source_id"] not in source_ids:
                row["source_id"] = None
            if row["document_id"] not in visible_ids:
                row["document_id"] = None
            row["origins"] = by_resource[row["resource_id"]]
        return rows
