"""C1 resource workbench. The trusted host supplies identity, discovery scope and scoped readers."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from itertools import batched
import json

from .domains.c_resources.c1_inputs import (
    DocumentForm, GraphForm, GraphManifest, RelationForm, ResourceKey, SourceKey,
)
from .domains.c_resources.c1_model import (
    C1Error, DataResource, DataSource, Document, Graph, Origin, Relational, valid_id,
)
from .domains.g_governance.access_control import AccessControl, AccessRequest
from .shared.errors import AuthorizationDenied
from .shared.security_context import CallMode, SecurityContext


@dataclass(frozen=True, repr=False)
class C1WorkbenchDependencies:
    tenant_for: Callable
    audit: Callable
    catalog_ids: Callable  # (evidence, section) -> visible IDs in this tenant
    relation_reader: object
    table_names: Callable | None = None  # (evidence, SourceKey, database) -> frozenset
    graph_manifest: Callable | None = None  # (evidence, ResourceKey) -> approved GraphManifest
    columns_for: Callable | None = None  # narrow a full c1.structure.read grant


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _enabled(row):
    if "enabled" not in row:
        raise C1Error("C1_SCHEMA_REQUIRED")
    return bool(row["enabled"])


def _exact(data):
    return ResourceKey(**{k: getattr(data, k) for k in ResourceKey.model_fields})


class C1Workbench:
    def __init__(self, deps, c1, *, identity_provider, policy_provider):
        if not isinstance(deps, C1WorkbenchDependencies) or not all(callable(f) for f in (
            deps.tenant_for, deps.audit, deps.catalog_ids, getattr(deps.relation_reader, "read", None),
            getattr(deps.relation_reader, "read_available", None),
        )):
            raise ValueError("C1 requires trusted workbench dependencies")
        self._deps, self._c1, self._identity = deps, c1, identity_provider
        self._access = AccessControl(identity_provider, policy_provider)
        self.audit = deps.audit

    def actor(self, evidence):
        context = self._identity.authenticate(evidence)
        tenant = self._deps.tenant_for(evidence)
        if (not isinstance(context, SecurityContext) or context.mode != CallMode.DELEGATED
                or not isinstance(tenant, str) or not tenant.strip()):
            raise AuthorizationDenied()
        return tenant, context.user.subject

    def _grant(self, evidence, action, data, *more):
        tenant, _ = self.actor(evidence)
        scope = {f"tenant/{tenant}", f"c1/source/{data.source_id}", *more}
        if hasattr(data, "resource_id"):
            scope.add(f"c1/resource/{data.resource_id}")
        if hasattr(data, "source_revision"):
            scope.add(f"c1/source/{data.source_id}/revision/{data.source_revision}")
        if hasattr(data, "resource_revision"):
            scope.add(f"c1/resource/{data.resource_id}/revision/{data.resource_revision}")
        self._access.authorize(evidence, AccessRequest("c1." + action, "c1.metadata", frozenset(scope)))

    def _ids(self, evidence, section):
        tenant, _ = self.actor(evidence)
        self._access.authorize(evidence, AccessRequest("c1.catalog", "c1.metadata",
                                                      frozenset((f"tenant/{tenant}", f"c1/{section}"))))
        ids = self._deps.catalog_ids(evidence, section)
        if type(ids) not in (list, tuple, frozenset) or not all(valid_id(k) for k in ids):
            raise AuthorizationDenied()
        return sorted(set(ids))

    def catalog(self, evidence, data, **_):
        sources = self._ids(evidence, "sources")
        if data.source_id:
            sources = [data.source_id] if data.source_id in sources else []
        items = []
        if data.section == "sources":
            for batch in batched(sources, 32):
                for row in self._c1.list_sources(evidence, batch, query=data.query):
                    if not data.kind or row["kind"] == data.kind:
                        items.append(dict(source_id=row["source_id"], source_revision=row["revision"],
                                          kind=row["kind"], title=row["title"], enabled=_enabled(row)))
        else:
            resources = self._ids(evidence, "resources")
            for batch in batched(resources, 32):
                for group in batched(sources, 32):
                    for row in self._c1.list_resources(evidence, batch, source_ids=group, query=data.query):
                        if not data.kind or row["kind"] == data.kind:
                            items.append(dict(source_id=row["source_id"], resource_id=row["resource_id"],
                                              resource_revision=row["revision"], kind=row["kind"],
                                              title=row["title"]))
            items.sort(key=lambda item: item["resource_id"])
        return dict(items=items[data.offset:data.offset + data.limit], total=len(items))

    def _source(self, evidence, data, *, active=True):
        self._grant(evidence, "physical", data)
        row = self._c1.get_source(evidence, data.source_id)
        if row["revision"] != data.source_revision:
            raise C1Error("WRITE_CONFLICT")
        if not _enabled(row) and active:
            raise C1Error("SOURCE_DISABLED")
        return row

    def source(self, evidence, data, **_):
        row = self._source(evidence, data, active=False)
        result = dict(source_id=data.source_id, source_revision=data.source_revision, enabled=_enabled(row),
                      kind=row["kind"], title=row["title"], host=row["host"], port=row["port"])
        if row["credential_ref"]:
            self._grant(evidence, "credential.read", data, "c1/credential/" + row["credential_ref"])
            result["credential_ref"] = row["credential_ref"]
        return result

    def _configuration(self, evidence, data):
        source = DataSource(**data.model_dump(exclude={"expected_revision"}))
        source.validate()
        self._grant(evidence, "configure", data)
        if source.kind != "DOCUMENT" and not source.credential_ref:
            raise C1Error("CREDENTIAL_REQUIRED")
        if source.credential_ref:
            self._grant(evidence, "credential.use", data, "c1/credential/" + source.credential_ref,
                        f"c1/endpoint/{source.kind}/{source.host}/{source.port}")
        return source

    def check(self, evidence, data, **_):
        self._configuration(evidence, data)
        return dict(configuration="COMPLETE", connectivity="NOT_CHECKED")

    def save_source(self, evidence, data, *, rid, **_):
        source = self._configuration(evidence, data)
        if data.expected_revision is None:
            revision = self._c1.register_source(evidence, source, require_enabled=True)
        else:
            self._source(evidence, SourceKey(source_id=data.source_id, source_revision=data.expected_revision),
                         active=False)
            revision = self._c1.update_source(evidence, source, expected_revision=data.expected_revision)
        return dict(request_id=rid, source_id=data.source_id, source_revision=revision)

    def state(self, evidence, data, *, rid, **_):
        self._source(evidence, data, active=False)
        revision = self._c1.set_enabled(evidence, data.source_id, expected_revision=data.source_revision,
                                       enabled=data.enabled)
        return dict(request_id=rid, source_id=data.source_id, source_revision=revision, enabled=data.enabled)

    def tables(self, evidence, data, **_):
        key = SourceKey(source_id=data.source_id, source_revision=data.source_revision)

        def binding():
            row = self._source(evidence, key)
            if row["kind"] != "MYSQL" or not row["credential_ref"] or not self._deps.table_names:
                raise C1Error("STRUCTURE_UNAVAILABLE")
            self._grant(evidence, "tables", key, "c1/database/" + data.database)
            allowed = self._deps.table_names(evidence, key, data.database)
            if type(allowed) is not frozenset:
                raise AuthorizationDenied()
            return DataSource(**{k: row[k] for k in DataSource.__dataclass_fields__}), allowed

        source, allowed = binding()
        try:
            items = self._deps.relation_reader.tables(source, data.database, allowed)
        except AuthorizationDenied:
            raise
        except Exception:
            raise C1Error("STRUCTURE_UNAVAILABLE") from None
        if binding() != (source, allowed):
            raise C1Error("WRITE_CONFLICT")
        return dict(**data.model_dump(), items=items)

    def save_resource(self, evidence, data, *, rid, **_):
        self._source(evidence, data)
        kind = {RelationForm: Relational, GraphForm: Graph, DocumentForm: Document}[type(data.location)]
        location = kind(**data.location.model_dump(by_alias=True))
        resource = DataResource(data.resource_id, data.source_id, data.title, location,
                                tuple(Origin(**item.model_dump()) for item in data.origins))
        resource.validate()
        target = data.location.model_dump(by_alias=True, exclude={
            "description", "document_type", "author", "summary", "external_id",
        })
        self._grant(evidence, "bind", data, "c1/location/" + _digest(target))
        if data.expected_revision is None:
            revision = self._c1.register_resource(evidence, resource, source_revision=data.source_revision)
        else:
            revision = self._c1.update_resource(evidence, resource, source_revision=data.source_revision,
                                                expected_revision=data.expected_revision)
        return dict(request_id=rid, source_id=data.source_id, source_revision=data.source_revision,
                    resource_id=data.resource_id, resource_revision=revision, kind=resource.kind)

    def _resource(self, evidence, data, *, editing=False):
        source = self._source(evidence, data, active=not editing)
        if editing:
            row = self._c1.editable_resource(evidence, data.resource_id, data.source_id)
        else:
            row = self._c1.get_resource(evidence, data.resource_id, source_ids=(data.source_id,))
        if row["revision"] != data.resource_revision:
            raise C1Error("WRITE_CONFLICT")
        if row["kind"] not in ("RELATIONAL", "GRAPH", "DOCUMENT"):
            raise C1Error("INVALID_INPUT")
        return source, row

    def resource(self, evidence, data, **_):
        source, row = self._resource(evidence, data, editing=True)
        form = {"RELATIONAL": RelationForm, "GRAPH": GraphForm, "DOCUMENT": DocumentForm}[row["kind"]]
        fields = [field.alias or k for k, field in form.model_fields.items()]
        location = {k: row["location"].get(k) for k in fields}
        if row["kind"] == "RELATIONAL":
            location["supply_mode"] = row["supply_mode"]
        return dict(**data.model_dump(), enabled=_enabled(source), title=row["title"], kind=row["kind"],
                    location=location, origins=row["origins"])

    def _graph(self, evidence, key, source, row):
        self._grant(evidence, "graph.manifest", key)
        if not self._deps.graph_manifest or not source.get("credential_ref"):
            raise C1Error("STRUCTURE_UNAVAILABLE")
        manifest = self._deps.graph_manifest(evidence, key)
        if (not isinstance(manifest, GraphManifest) or _exact(manifest) != key
                or manifest.load_batch_id != row["location"].get("load_batch_id")):
            raise C1Error("STRUCTURE_UNAVAILABLE")
        labels = {n.label for n in manifest.nodes}
        edge_types = {(e.start, e.relationship, e.end) for e in manifest.edges}
        if (len(labels) != len(manifest.nodes) or len(edge_types) != len(manifest.edges)
                or any(len(set(n.keys)) != len(n.keys) for n in manifest.nodes)
                or any(len(set(row.properties)) != len(row.properties) for row in (*manifest.nodes, *manifest.edges))
                or any(e.start not in labels or e.end not in labels for e in manifest.edges)):
            raise C1Error("STRUCTURE_UNAVAILABLE")
        if self._resource(evidence, key) != (source, row):
            raise C1Error("WRITE_CONFLICT")
        self._grant(evidence, "graph.manifest", key)
        return dict(**manifest.model_dump(), kind="GRAPH", digest=_digest(manifest.model_dump()),
                    observed_at=datetime.now(UTC).isoformat(), evidence="MANIFEST")

    def selection_scope(self, evidence, key, native):
        """Use the same field authorization and fingerprint for C1 display and A5 authoring."""
        names = {col.name for col in native.columns}
        if self._deps.columns_for is not None:
            allowed = self._deps.columns_for(evidence, key)
            if type(allowed) is not frozenset:
                raise AuthorizationDenied()
            names.intersection_update(allowed)
        if not names:
            raise AuthorizationDenied()
        self._grant(evidence, "physical", key)
        return frozenset(names), _digest([key.model_dump(), native.digest, sorted(names)])

    def structure(self, evidence, data, *, probe=False, **_):
        key = _exact(data)
        source, row = self._resource(evidence, key)
        if row["kind"] == "GRAPH" and not probe:
            result = self._graph(evidence, key, source, row)
        elif row["kind"] == "RELATIONAL":
            params = dict(source_id=key.source_id, source_revision=key.source_revision,
                          resource_id=key.resource_id, revision=key.resource_revision)
            if probe:
                self._grant(evidence, "readiness", key)
                observation = self._c1.relation_readiness(evidence, **params).relation
            else:
                observation = self._c1.read_relation_structure(evidence, **params)
            native = observation.native
            names, fingerprint = self.selection_scope(evidence, key, native)
            result = dict(**key.model_dump(), kind="RELATIONAL", native_digest=native.digest,
                          digest=fingerprint,
                          observed_at=observation.observed_at.isoformat(), object_type=native.object_type,
                          evidence="READINESS" if probe else "STRUCTURE",
                          columns=[asdict(c) for c in native.columns if c.name in names],
                          primary_key=list(native.primary_key) if names.issuperset(native.primary_key) else [],
                          unique_keys=[dict(name=n, columns=[dict(name=c, prefix=p) for c, p in cols])
                                       for n, cols in native.unique_keys if all(c in names for c, _ in cols)])
        else:
            raise C1Error("INVALID_INPUT")
        if data.digest is not None and result["digest"] != data.digest:
            raise C1Error("STRUCTURE_CHANGED")
        return result

    def readiness(self, evidence, data, **kwargs):
        return self.structure(evidence, data, probe=True, **kwargs)
