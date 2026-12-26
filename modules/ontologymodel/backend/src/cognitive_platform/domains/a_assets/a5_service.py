"""A5 application boundary over public B1, C1 and G1 services."""

from datetime import UTC, datetime
from hashlib import sha256
import re
from typing import Callable, Protocol

from pydantic import TypeAdapter, ValidationError

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model, Version
from cognitive_platform.domains.c_resources.c1_model import C1Error
from cognitive_platform.domains.c_resources.c1_inputs import ResourceKey, Selection
from cognitive_platform.domains.g_governance.access_control import AccessControl, AccessRequest
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, SecurityContext

from .a123_model import AssetKind, ProfessionalRef
from .a5_model import (A5Error, Candidate, DerivationInput, FormalRevision, RelationStructure, Resource, Snapshot,
                       Token, candidate_digest, publication_owner)
from .a5_graph import inspect_graph
from .a5_validation import (
    ObservedRelationStructure, SelectedRelation, check_selection, inspect, structure_digest, structure_matches,
)
from .a6_model import AssetVersion, ProfessionalVersion


class StructureReader(Protocol):
    def read(self, evidence: object, ref: Resource) -> RelationStructure | None: ...


_MYSQL_SCALARS = {
    **dict.fromkeys(("char", "varchar", "tinytext", "text", "mediumtext", "longtext", "enum", "set", "json"), "string"),
    **dict.fromkeys(("tinyint", "smallint", "mediumint", "int", "integer", "bigint", "year"), "integer"),
    **dict.fromkeys(("decimal", "numeric", "float", "double", "real"), "decimal"),
    **dict.fromkeys(("datetime", "timestamp"), "dateTime"),
    **dict.fromkeys(("bool", "boolean", "bit"), "boolean"),
    "date": "date", "time": "time",
}


class C1StructureReader:
    """Project a C1 observation into the existing A5 StructureReader contract."""

    def __init__(self, c1, *, selection_scope=None):
        self._c1 = c1
        self._selection_scope = selection_scope

    def read(self, evidence: object, ref: Resource) -> RelationStructure | None:
        try:
            result = self._c1.read_relation_structure(evidence, source_id=ref.source_id,
                                                      source_revision=ref.source_revision,
                                                      resource_id=ref.resource_id, revision=ref.revision)
        except C1Error:
            return None
        args = (
            result.source_id, result.source_revision, result.resource_id, result.revision,
            result.database, result.table,
            tuple((column.name, _MYSQL_SCALARS.get(column.data_type, "unsupported")) for column in result.native.columns),
            result.native.digest,
        )
        if self._selection_scope is None:
            return ObservedRelationStructure(*args)
        key = ResourceKey(source_id=ref.source_id, source_revision=ref.source_revision,
                          resource_id=ref.resource_id, resource_revision=ref.revision)
        native = result.native
        visible, digest = self._selection_scope(evidence, key, native)
        unique = [native.primary_key] if native.primary_key else []
        unique.extend(tuple(name for name, _ in parts) for _, parts in native.unique_keys
                      if parts and all(prefix is None for _, prefix in parts))
        return SelectedRelation(*args, digest, visible, tuple(unique),
                                frozenset(c.name for c in native.columns if c.nullable), native.foreign_keys)


class _Authenticated:
    def __init__(self, provider, evidence):
        self.context = provider.authenticate(evidence) if provider is not None else None

    def authenticate(self, evidence):
        return self.context


_TOKEN = TypeAdapter(Token)


def _token(value):
    try:
        return _TOKEN.validate_python(value, strict=True)
    except ValidationError:
        raise A5Error("INVALID_INPUT") from None


def _revision(value):
    if type(value) is not int or not 1 <= value < 2**64 - 1:
        raise A5Error("INVALID_REVISION")


def _candidate(value):
    if type(value) is not Candidate:
        raise A5Error("INVALID_INPUT")
    try:
        return Candidate.model_validate(value)
    except ValidationError:
        raise A5Error("INVALID_INPUT") from None


class A5Service:
    def __init__(self, repository, *, b1, c1, structure=None, identity_provider=None, policy_provider=None,
                 publication_version: Callable[[object, ProfessionalRef], AssetVersion] | None = None,
                 graph_structure=None):
        self._graph_structure = graph_structure
        self._repository = repository
        self._b1, self._c1, self._structure = b1, c1, structure
        self._identity, self._policy = identity_provider, policy_provider
        self._publication_version = publication_version

    def _access(self, evidence):
        try:
            identity = _Authenticated(self._identity, evidence)
        except Exception:
            raise AuthorizationDenied() from None
        return AccessControl(identity, self._policy), identity

    @staticmethod
    def _authorize(access, evidence, action, mapping_id, candidate=None):
        scope = {f"a5/mapping/{mapping_id}"}
        if candidate is not None:
            scope.update(f"c1/resource/{ref.resource_id}" for ref in candidate.resources)
        access.authorize(evidence, AccessRequest(f"a5.{action}", "a5.mapping", frozenset(scope)))

    def _effective_b1(self, evidence, candidate, expected_asset_id):
        anchor = candidate.b1
        ref = ProfessionalRef(AssetKind.B1_MODEL, anchor.model, anchor.domain)
        if self._publication_version is None:
            raise AuthorizationDenied()
        try:
            effective = self._publication_version(evidence, ref)
        except Exception:
            raise AuthorizationDenied() from None
        if (type(effective) is not AssetVersion
                or (expected_asset_id is not None and effective.asset_id != expected_asset_id)):
            raise AuthorizationDenied()
        if effective.key != ProfessionalVersion(ref, anchor.version) or effective.digest != anchor.digest:
            raise A5Error("B1_VERSION_MISMATCH")
        return effective

    def _dependencies(self, evidence, candidate, *, exact):
        anchor = candidate.b1
        key = Version(Model(anchor.domain, anchor.model), anchor.version)
        if not key.valid():
            raise A5Error("INVALID_B1_VERSION")
        try:
            package = self._b1.read_package(evidence, key)
        except B1Error as failure:
            if failure.code == "NOT_FOUND":
                raise A5Error("INVALID_B1_VERSION") from None
            raise
        if package["key"] != key or package["digest"] != anchor.digest:
            raise A5Error("B1_VERSION_MISMATCH")
        expected_kind = "RELATIONAL" if candidate.kind == "RELATIONAL" else "GRAPH"
        expected_source = "MYSQL" if expected_kind == "RELATIONAL" else "NEO4J"
        relations = {}
        for ref in candidate.resources:
            try:
                source = self._c1.get_source(evidence, ref.source_id)
                resource = self._c1.get_resource(evidence, ref.resource_id, source_ids=(ref.source_id,))
            except C1Error as failure:
                if failure.code == "NOT_FOUND":
                    raise A5Error("INVALID_C1_RESOURCE") from None
                raise
            if (source["source_id"], resource["resource_id"], resource["source_id"]) != (
                    ref.source_id, ref.resource_id, ref.source_id):
                raise A5Error("INVALID_C1_RESOURCE")
            if not source.get("enabled", True):
                raise A5Error("INVALID_C1_RESOURCE")
            if source["kind"] != expected_source or resource["kind"] != expected_kind:
                raise A5Error("C1_KIND_MISMATCH")
            if exact and (resource["revision"], source["revision"]) != (ref.revision, ref.source_revision):
                raise A5Error("C1_VERSION_MISMATCH")
            if exact and expected_kind == "RELATIONAL":
                structure = self._structure.read(evidence, ref) if self._structure is not None else None
                if not structure_matches(structure, ref, resource["location"]):
                    raise A5Error("STRUCTURE_UNAVAILABLE")
                relations[ref.resource_id] = structure
        if len({(value.source_id, value.database, value.table) for value in relations.values()}) != len(relations):
            raise A5Error("DUPLICATE_RELATION_LOCATION")
        return key, package, relations

    def _manifest(self, evidence, candidate):
        if candidate.kind != "PROPERTY_GRAPH" or len(candidate.resources) != 1 or candidate.graph_import is not None:
            raise A5Error("INVALID_GRAPH_MAPPING")
        if self._graph_structure is None:
            raise A5Error("STRUCTURE_UNAVAILABLE")
        ref, detail = candidate.resources[0], candidate.graph
        key = Selection(source_id=ref.source_id, source_revision=ref.source_revision,
                        resource_id=ref.resource_id, resource_revision=ref.revision)
        manifest = self._graph_structure(evidence, key)
        if (manifest["kind"] != "GRAPH" or manifest["digest"] != detail.manifest_digest
                or manifest["load_batch_id"] != detail.load_batch_id):
            raise A5Error("C1_STRUCTURE_MISMATCH")
        return manifest

    @staticmethod
    def _digest(candidate, relations):
        return candidate.graph.manifest_digest if candidate.graph else structure_digest(relations)

    def _inspect(self, evidence, candidate):
        key, package, relations = self._dependencies(evidence, candidate, exact=True)
        entities = self._b1.browse(evidence, key)["entities"] if candidate.kind == "RELATIONAL" or candidate.graph else ()
        issues = inspect(candidate, entities, relations)
        if candidate.graph:
            issues += inspect_graph(candidate.graph, entities, self._manifest(evidence, candidate))
        return issues, package, relations

    def validate(self, evidence, mapping_id, candidate, *, selections=None):
        _token(mapping_id)
        access, _ = self._access(evidence)
        candidate = _candidate(candidate)
        self._authorize(access, evidence, "validate", mapping_id, candidate)
        issues, _, relations = self._inspect(evidence, candidate)
        if not check_selection(candidate, relations, selections):
            raise A5Error("C1_STRUCTURE_MISMATCH")
        return issues

    def verify_version(self, evidence, mapping_id, *, revision, mapping_digest, asset_id, selections):
        snapshot = self.get(evidence, mapping_id, revision=revision)
        if candidate_digest(snapshot.candidate) != mapping_digest or (
                snapshot.candidate.kind != "RELATIONAL" and not snapshot.candidate.graph):
            raise A5Error("WRITE_CONFLICT")
        access, _ = self._access(evidence)
        self._authorize(access, evidence, "validate", mapping_id, snapshot.candidate)
        self._effective_b1(evidence, snapshot.candidate, asset_id)
        derived = self._checked_derivation(evidence, snapshot)
        if not check_selection(snapshot.candidate, {r.resource_id: r for r in derived.relations}, selections):
            raise A5Error("C1_STRUCTURE_MISMATCH")
        return snapshot

    def create(self, evidence, mapping_id, candidate, *, selections=None):
        return self._write(evidence, mapping_id, candidate, None, selections)

    def revise(self, evidence, mapping_id, candidate, *, expected_revision, selections=None):
        _revision(expected_revision)
        return self._write(evidence, mapping_id, candidate, expected_revision, selections)

    def _write(self, evidence, mapping_id, candidate, expected, selections):
        _token(mapping_id)
        access, identity = self._access(evidence)
        action = "create" if expected is None else "revise"
        candidate = _candidate(candidate)
        self._authorize(access, evidence, action, mapping_id, candidate)
        if expected is not None:
            with self._repository.transaction(readonly=True) as store:
                previous = store.get(mapping_id)
            self._readable(access, evidence, mapping_id, previous, action)
            if previous.revision != expected:
                raise A5Error("WRITE_CONFLICT")
            if previous.candidate.kind != candidate.kind or bool(previous.candidate.graph) != bool(candidate.graph):
                raise A5Error("IMMUTABLE_KIND")
        diagnostics, package, relations = self._inspect(evidence, candidate)
        if not check_selection(candidate, relations, selections):
            raise A5Error("C1_STRUCTURE_MISMATCH")
        if diagnostics:
            raise A5Error("STATIC_INVALID", diagnostics)
        context = identity.context
        snapshot = Snapshot(mapping_id=mapping_id, revision=(expected or 0) + 1, candidate=candidate,
                            members=tuple((name, digest) for name, _, digest in package["members"]),
                            user=context.user.subject, client=context.client.subject if context.client else None,
                            recorded_at=datetime.now(UTC).isoformat(), structure_digest=self._digest(candidate, relations),
                            diagnostics=diagnostics)
        with self._repository.transaction() as store:
            store.append(snapshot, expected)
        return snapshot

    def _readable(self, access, evidence, mapping_id, snapshot, action, *, check_structure=False):
        if snapshot is None:
            raise A5Error("NOT_FOUND")
        self._authorize(access, evidence, action, mapping_id, snapshot.candidate)
        _, _, relations = self._dependencies(evidence, snapshot.candidate, exact=check_structure)
        if check_structure:
            check_selection(snapshot.candidate, relations)
            if snapshot.candidate.graph:
                self._manifest(evidence, snapshot.candidate)
            if self._digest(snapshot.candidate, relations) != snapshot.structure_digest:
                raise A5Error("C1_STRUCTURE_MISMATCH")
        return snapshot

    def get(self, evidence, mapping_id, *, revision=None, check_structure=False):
        _token(mapping_id)
        if revision is not None:
            _revision(revision)
        access, _ = self._access(evidence)
        self._authorize(access, evidence, "read", mapping_id)
        with self._repository.transaction(readonly=True) as store:
            snapshot = store.get(mapping_id, revision)
        return self._readable(access, evidence, mapping_id, snapshot, "read", check_structure=check_structure)

    @staticmethod
    def _formal_snapshot(store, release):
        snapshot = store.get(release.mapping_id, release.revision)
        if snapshot is None:
            raise A5Error("STORAGE_ERROR")
        return snapshot

    def get_formal_revision(self, evidence, mapping_id):
        _token(mapping_id)
        access, _ = self._access(evidence)
        self._authorize(access, evidence, "read", mapping_id)
        with self._repository.transaction(readonly=True) as store:
            release = store.get_formal_revision(mapping_id)
            if release is not None:
                snapshot = self._formal_snapshot(store, release)
                self._authorize(access, evidence, "read", mapping_id, snapshot.candidate)
        return release

    def get_effective_revision(self, evidence, mapping_id):
        release = self.get_formal_revision(evidence, mapping_id)
        if release is None:
            raise A5Error("FORMAL_REVISION_NOT_FOUND")
        if release.status == "REVOKED":
            raise A5Error("FORMAL_REVISION_REVOKED")
        return release

    def publish(self, evidence, mapping_id, revision, *, expected_generation, operation_id=None,
                expected_candidate_digest=None, expected_asset_id=None):
        _revision(revision)
        if operation_id is not None and (type(operation_id) is not str or not re.fullmatch(r"[0-9a-f]{32}", operation_id)):
            raise A5Error("INVALID_INPUT")
        return self._change_formal(evidence, mapping_id, revision, expected_generation, operation_id,
                                   expected_candidate_digest=expected_candidate_digest,
                                   expected_asset_id=expected_asset_id)

    def revoke(self, evidence, mapping_id, *, expected_generation, expected_kind=None):
        return self._change_formal(evidence, mapping_id, None, expected_generation, expected_kind=expected_kind)

    def _change_formal(self, evidence, mapping_id, revision, expected_generation, operation_id=None, *,
                       expected_candidate_digest=None, expected_asset_id=None, expected_kind=None):
        _token(mapping_id)
        if type(expected_generation) is not int or not 0 <= expected_generation < 2**64 - 1:
            raise A5Error("INVALID_REVISION")
        access, identity = self._access(evidence)
        action = "publish" if revision is not None else "revoke"
        if action == "publish" and (not isinstance(identity.context, SecurityContext)
                                    or identity.context.mode is not CallMode.DELEGATED):
            raise AuthorizationDenied()
        self._authorize(access, evidence, action, mapping_id)
        snapshot = previous = None
        with self._repository.transaction(readonly=True) as store:
            current = store.get_formal_revision(mapping_id)
            if current is not None:
                previous = self._formal_snapshot(store, current)
                self._authorize(access, evidence, action, mapping_id, previous.candidate)
            generation = current.generation if current is not None else 0
            if expected_generation != generation:
                raise A5Error("WRITE_CONFLICT")
            if revision is not None:
                snapshot = store.get(mapping_id, revision)
                if snapshot is None:
                    raise A5Error("NOT_FOUND")
                if (snapshot.mapping_id, snapshot.revision) != (mapping_id, revision):
                    raise A5Error("STORAGE_ERROR")
                self._authorize(access, evidence, action, mapping_id, snapshot.candidate)
                digest = candidate_digest(snapshot.candidate)
                if expected_candidate_digest is not None and expected_candidate_digest != digest:
                    raise AuthorizationDenied()
                if current is not None and current.status == "PUBLISHED" and current.revision == revision:
                    raise A5Error("ALREADY_PUBLISHED")
            else:
                if current is None:
                    raise A5Error("FORMAL_REVISION_NOT_FOUND")
                if current.status == "REVOKED":
                    raise A5Error("FORMAL_REVISION_REVOKED")
                if expected_kind is not None and (previous.candidate.kind != expected_kind or
                        (expected_kind == "PROPERTY_GRAPH" and not previous.candidate.graph)):
                    raise A5Error("IMMUTABLE_KIND")
                revision = current.revision
        if snapshot is not None:
            effective = self._effective_b1(evidence, snapshot.candidate, expected_asset_id)
        release = FormalRevision(mapping_id=mapping_id, revision=revision, generation=expected_generation + 1,
                                 status="PUBLISHED" if action == "publish" else "REVOKED")
        with self._repository.transaction() as store:
            if snapshot is not None:
                if store.get(mapping_id, revision) != snapshot:
                    raise A5Error("WRITE_CONFLICT")
                try:
                    self._checked_derivation(evidence, snapshot)
                except (AuthorizationDenied, A5Error, B1Error, C1Error):
                    raise
                except Exception:
                    raise A5Error("STORAGE_ERROR") from None
                if self._effective_b1(evidence, snapshot.candidate, expected_asset_id) != effective:
                    raise A5Error("WRITE_CONFLICT")
                fresh_access, fresh_identity = self._access(evidence)
                if fresh_identity.context != identity.context:
                    raise AuthorizationDenied()
                if previous is not None:
                    self._authorize(fresh_access, evidence, action, mapping_id, previous.candidate)
                self._authorize(fresh_access, evidence, action, mapping_id, snapshot.candidate)
            store.set_formal_revision(release, expected_generation)
            if operation_id is not None:
                store.mark_operation_published(operation_id, publication_owner(identity.context), release, digest)
        return release

    def list(self, evidence, mapping_ids, *, b1=None, resource_id=None, kind=None):
        if type(mapping_ids) not in (tuple, list) or not 1 <= len(mapping_ids) <= 32:
            raise AuthorizationDenied()
        access, _ = self._access(evidence)
        ids = tuple(dict.fromkeys(_token(mapping_id) for mapping_id in mapping_ids))
        visible = []
        for mapping_id in ids:
            try:
                self._authorize(access, evidence, "read", mapping_id)
            except AuthorizationDenied:
                continue
            visible.append(mapping_id)
        if not visible:
            raise AuthorizationDenied()
        with self._repository.transaction(readonly=True) as store:
            rows = [(mapping_id, store.get(mapping_id)) for mapping_id in visible]
        results = []
        for mapping_id, snapshot in rows:
            try:
                item = self._readable(access, evidence, mapping_id, snapshot, "read")
            except AuthorizationDenied:
                continue
            except A5Error as failure:
                if failure.code in ("NOT_FOUND", "INVALID_C1_RESOURCE", "INVALID_B1_VERSION", "B1_VERSION_MISMATCH"):
                    continue
                raise
            candidate = item.candidate
            if ((b1 is None or candidate.b1 == b1) and (kind is None or candidate.kind == kind)
                    and (resource_id is None or any(ref.resource_id == resource_id for ref in candidate.resources))):
                results.append(item)
        return tuple(results)

    def published_graph(self, evidence, mapping_id, *, revision, generation):
        formal = self.get_effective_revision(evidence, mapping_id)
        if (formal.revision, formal.generation) != (revision, generation):
            raise A5Error("WRITE_CONFLICT")
        row = self.get(evidence, mapping_id, revision=revision, check_structure=True)
        if row.candidate.kind != "PROPERTY_GRAPH" or row.candidate.graph is None:
            raise A5Error("INVALID_GRAPH_MAPPING")
        self._effective_b1(evidence, row.candidate, None)
        return row

    def derivation_input(self, evidence, mapping_id, *, revision):
        _revision(revision)
        snapshot = self.get(evidence, mapping_id, revision=revision)
        access, _ = self._access(evidence)
        self._authorize(access, evidence, "derive", mapping_id, snapshot.candidate)
        if snapshot.candidate.kind != "RELATIONAL":
            raise A5Error("NOT_RELATIONAL")
        return self._checked_derivation(evidence, snapshot)

    def _checked_derivation(self, evidence, snapshot):
        diagnostics, package, relations = self._inspect(evidence, snapshot.candidate)
        if diagnostics:
            raise A5Error("STATIC_INVALID", diagnostics)
        if self._digest(snapshot.candidate, relations) != snapshot.structure_digest:
            raise A5Error("C1_STRUCTURE_MISMATCH")
        members = tuple(package["members"])
        if (not members or tuple((name, digest) for name, _, digest in members) != snapshot.members
                or any(sha256(content).hexdigest() != digest for _, content, digest in members)):
            raise A5Error("B1_SOURCE_INTEGRITY_ERROR")
        return DerivationInput(snapshot, tuple(relations.values()), members)
