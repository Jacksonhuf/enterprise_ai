"""Internal application service for C1 professional metadata."""

from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied

from .c1_model import C1Error, DataResource, DataSource, Derivative, text, valid_id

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


class C1Service:
    def __init__(self, repository, *, identity_provider=None, policy_provider=None):
        self._repository = repository
        self._access = AccessControl(identity_provider, policy_provider)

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
