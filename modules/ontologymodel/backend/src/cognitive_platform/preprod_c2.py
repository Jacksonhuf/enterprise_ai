"""Fail-closed pre-production ports for one approved C2 runtime configuration."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from typing import Any

import httpx
from pydantic import TypeAdapter

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows unit-test compatibility
    fcntl = None

from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_integration import CompatibilityApproval, ExactCompatibility
from cognitive_platform.domains.a_assets.a5_model import RelationStructure, Resource
from cognitive_platform.domains.a_assets.a6_model import AssetVersion, CompatibilityProof, ConsumerDependency
from cognitive_platform.domains.a_assets.a4_model import ExecutionConfigRef
from cognitive_platform.domains.c_resources.c2_dependencies import ConnectionRef
from cognitive_platform.domains.c_resources.c2_model import (
    AuditEvent,
    AuditReceipt,
    Binding,
    C2Error,
    ConfigRef,
    IRI,
    Query,
    QueryRequest,
    Ref,
    RuntimeKey,
    RuntimeStatus,
    Scope,
)
from cognitive_platform.domains.c_resources.c2_ontop import Deployment
from cognitive_platform.shared.security_context import PrincipalKind, SecurityContext


class PreprodC2ConfigurationError(ValueError):
    """Raised when the C2 deployment manifest is absent or inconsistent."""


_IRI = TypeAdapter(IRI)
_REF = TypeAdapter(Ref)


@dataclass(frozen=True, repr=False)
class QueryScope:
    object_item: str
    field_item: str | None
    operation: str
    subjects: tuple[str, ...]
    objects: tuple[str, ...] = ()
    batch_ref: str | None = None
    coverage_ref: str | None = None

    @classmethod
    def load(cls, raw: dict) -> "QueryScope":
        if type(raw) is not dict or not {"object_item", "operation", "subjects"} <= raw.keys() or (
            raw.keys() - {"object_item", "field_item", "operation", "subjects", "objects", "batch_ref", "coverage_ref"}
        ):
            raise ValueError("invalid C2 query scope")
        shape = Query.model_validate({key: raw[key] for key in ("object_item", "field_item", "operation") if key in raw})
        if shape.operation == "COUNT" and shape.field_item is not None:
            raise ValueError("COUNT cannot select a field")
        subjects = tuple(_IRI.validate_python(iri) for iri in _strings(raw["subjects"]))
        objects = tuple(_IRI.validate_python(iri) for iri in _strings(raw["objects"])) if "objects" in raw else ()
        if objects and shape.field_item is None:
            raise ValueError("object grants require a field")
        if len(set(subjects)) != len(subjects) or len(set(objects)) != len(objects):
            raise ValueError("duplicate scope IRI")
        batch = _REF.validate_python(raw["batch_ref"]) if "batch_ref" in raw else None
        coverage = _REF.validate_python(raw["coverage_ref"]) if "coverage_ref" in raw else None
        if coverage and not batch:
            raise ValueError("complete scope requires an approved batch")
        return cls(shape.object_item, shape.field_item, shape.operation, subjects, objects, batch, coverage)

    @property
    def key(self) -> tuple[str, str | None, str]:
        return (self.object_item, self.field_item, self.operation)


@dataclass(frozen=True, repr=False)
class PreprodC2Manifest:
    asset_id: str
    mapping_id: str
    query_id: str
    tenant_id: str
    users: tuple[str, ...]
    applications: tuple[str, ...]
    subject_iris: tuple[str, ...]
    config: ConfigRef
    binding: Binding
    endpoint: str
    source_id: str
    source_revision: int
    connection_host: str
    connection_port: int
    credential_ref: str
    dependency_revision: str
    audit_file: Path
    class_iri: str
    query_scopes: tuple[QueryScope, ...] = ()
    application_queries: tuple[tuple[str, tuple[QueryScope, ...]], ...] = ()
    count_object_item: str = "customer-order"

    @classmethod
    def load(cls, path: Path) -> "PreprodC2Manifest":
        try:
            raw = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_members)
            scope = raw["scope"]
            connection = raw["connection"]
            if type(scope) is not dict:
                raise ValueError("invalid C2 scope")
            applications = tuple(_strings(scope["applications"]))
            application_queries = scope.get("application_queries", {})
            if (
                type(application_queries) is not dict
                or not application_queries.keys() <= set(applications)
            ):
                raise ValueError("invalid C2 application query scopes")
            return cls(
                asset_id=_string(raw["asset_id"], 32),
                mapping_id=_string(raw["mapping_id"], 64),
                query_id=_string(raw["query_id"], 64),
                tenant_id=_string(scope["tenant_id"], 20),
                users=tuple(_strings(scope["users"])),
                applications=applications,
                subject_iris=tuple(_strings(scope["subject_iris"])),
                config=ConfigRef.model_validate(raw["config"]),
                binding=Binding.model_validate(raw["binding"]),
                endpoint=_string(raw["endpoint"], 512),
                source_id=_string(connection["source_id"], 64),
                source_revision=_positive(connection["source_revision"]),
                connection_host=_string(connection["host"], 253),
                connection_port=_positive(connection["port"]),
                credential_ref=_string(connection["credential_ref"], 96),
                dependency_revision=_string(raw["dependency_revision"], 64),
                audit_file=Path(_string(raw["audit_file"], 512)),
                class_iri=_IRI.validate_python(raw["class_iri"]),
                count_object_item=_string(raw.get("count_object_item", "customer-order"), 64),
                query_scopes=_query_scopes(scope.get("queries", [])),
                application_queries=tuple(
                    (app, _query_scopes(queries)) for app, queries in application_queries.items()
                ),
            )
        except (OSError, KeyError, TypeError, ValueError):
            # Validation errors can contain raw input, including other applications' scopes.
            raise PreprodC2ConfigurationError("C2 deployment manifest is invalid") from None

    def __post_init__(self) -> None:
        try:
            Query(object_item=self.count_object_item, operation="COUNT")
        except ValueError:
            raise PreprodC2ConfigurationError("Invalid C2 count object selector") from None
        app_ids = [app for app, _ in self.application_queries]
        if len(set(app_ids)) != len(app_ids) or not set(app_ids) <= set(self.applications):
            raise PreprodC2ConfigurationError(
                "C2 deployment manifest contains invalid application query scopes"
            )
        for scopes in (self.query_scopes, *(scopes for _, scopes in self.application_queries)):
            if len({query.key for query in scopes}) != len(scopes):
                raise PreprodC2ConfigurationError(
                    "C2 deployment manifest contains duplicate query scopes"
                )
        if (self.config.key.asset_id != self.asset_id or self.config.key.mapping_id != self.mapping_id
                or self.binding.config != self.config or not self.subject_iris
                or re.fullmatch(r"[a-f0-9]{64}", self.dependency_revision) is None
                or not self.users or not self.applications
                or not self.endpoint.startswith(("http://127.0.0.1:", "https://"))
                or not self.endpoint.endswith("/sparql")):
            raise PreprodC2ConfigurationError("C2 deployment manifest does not bind one exact asset")

    @property
    def key(self) -> RuntimeKey:
        return self.config.key

    @property
    def connection(self) -> ConnectionRef:
        return ConnectionRef(
            self.source_id, self.source_revision, self.connection_host,
            self.connection_port, self.credential_ref,
        )

    def permits(self, context: SecurityContext) -> bool:
        tenant = f"{self.tenant_id}/"
        return (
            context.user.subject in self.users
            and context.user.subject.startswith(tenant)
            and context.client is not None
            and context.client.subject in self.applications
            and context.client.subject.startswith(tenant)
        )

    def queries_for_application(self, application: str) -> tuple[QueryScope, ...] | None:
        """Return the exact override; only None means that no override exists."""
        return next((scopes for app, scopes in self.application_queries if app == application), None)


def _unique_members(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate C2 manifest member")
    return result


def _query_scopes(raw: Any) -> tuple[QueryScope, ...]:
    if type(raw) is not list or len(raw) > 32:
        raise ValueError("invalid C2 query scopes")
    return tuple(QueryScope.load(item) for item in raw)


def _string(value: Any, maximum: int) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum or not value.isprintable():
        raise ValueError("invalid string")
    return value


def _positive(value: Any) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("invalid positive integer")
    return value


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list) or not value or len(value) > 100:
        raise ValueError("invalid string list")
    return [_string(item, 1024) for item in value]


class PreprodC2Ports:
    """Host-owned C2 ports backed by one immutable manifest and the C1 metadata store."""

    def __init__(self, manifest_path: Path, connect):
        self.manifest = PreprodC2Manifest.load(manifest_path)
        self._connect = connect
        self._queries: C2CountQueries | None = None
        self._compatibility: ExactCompatibility | None = None
        self.execution_references = _ExecutionReferencePort(self)
        self.deployment_resolver = _DeploymentResolverPort(self)
        self.scope_authority = _ScopeAuthorityPort(self)

    def bind(self, providers) -> None:
        manifest = self.manifest

        class Provider:
            def get_runtime_status(self, evidence, key):
                status = providers.c2_status(evidence, key)
                if status.ref != manifest.config or status.binding != manifest.binding:
                    raise C2Error("CONFIG_NOT_ACTIVE")
                return status

            def execute_semantic_query(self, evidence, request):
                return providers.c2_query.execute_semantic_query(evidence, request)

        query = Query(object_item=manifest.count_object_item, operation="COUNT")
        fixed = _FixedQuery(manifest.query_id, query)
        self._queries = C2CountQueries(Provider(), manifest.key, fixed, query)
        self._compatibility = ExactCompatibility(_CompatibilityLookup(self._queries, manifest.dependency_revision))

    def stored_status(self, key: RuntimeKey, *, ref: ConfigRef | None = None) -> RuntimeStatus:
        if key != self.manifest.key or (ref is not None and ref != self.manifest.config):
            raise C2Error("CONFIG_NOT_FOUND")
        with closing(self._connect()) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    """SELECT runtime_status FROM c2_runtime_slot s
                         JOIN c2_runtime_config c
                           ON c.asset_id=s.asset_id AND c.mapping_id=s.mapping_id
                          AND c.revision=s.current_revision
                        WHERE s.asset_id=%s AND s.mapping_id=%s""",
                    (self.manifest.asset_id, self.manifest.mapping_id),
                )
                row = cursor.fetchone()
            finally:
                cursor.close()
        if row is None:
            raise C2Error("CONFIG_NOT_ACTIVE")
        status = (RuntimeStatus.model_validate_json(row[0]) if isinstance(row[0], str)
                  else RuntimeStatus.model_validate(row[0]))
        if status.status != "ACTIVE" or status.ref != self.manifest.config:
            raise C2Error("CONFIG_NOT_ACTIVE")
        return status

    def resolve_deployment(self, configuration, connection) -> Deployment | None:
        manifest = self.manifest
        if configuration.ref != manifest.config or connection != manifest.connection:
            return None
        return Deployment(
            binding=manifest.binding,
            endpoint=manifest.endpoint,
            obda_digest=configuration.obda_digest,
            ontology_digest=configuration.ontology_digest,
            connection_digest=configuration.dependencies.connection_digest,
        )

    def read(self, evidence, resource: Resource) -> RelationStructure | None:
        if not isinstance(resource, Resource) or resource.source_id != self.manifest.source_id:
            return None
        with closing(self._connect()) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    """SELECT s.revision, s.kind, r.revision, r.location
                         FROM c1_source s
                         JOIN c1_resource r ON r.source_id = s.source_id
                        WHERE s.source_id = %s AND r.resource_id = %s""",
                    (resource.source_id, resource.resource_id),
                )
                row = cursor.fetchone()
                if row is None:
                    return None
                source_revision, source_kind, revision, location_raw = row
                if ((source_revision, source_kind, revision)
                        != (resource.source_revision, "MYSQL", resource.revision)):
                    return None
                location = json.loads(location_raw) if isinstance(location_raw, str) else location_raw
                database = _string(location.get("database"), 128)
                table = _string(location.get("object_name"), 128)
                cursor.execute(
                    """SELECT COLUMN_NAME, DATA_TYPE
                         FROM information_schema.COLUMNS
                        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                        ORDER BY ORDINAL_POSITION""",
                    (database, table),
                )
                columns = tuple((name, _scalar_type(kind)) for name, kind in cursor.fetchall())
            finally:
                cursor.close()
        if not columns or any(kind == "unsupported" for _, kind in columns):
            return None
        return RelationStructure(
            source_id=resource.source_id,
            source_revision=resource.source_revision,
            resource_id=resource.resource_id,
            revision=resource.revision,
            database=database,
            table=table,
            columns=columns,
        )

    def resource(self, evidence, resource: Resource) -> str | None:
        structure = self.read(evidence, resource)
        if structure is None:
            return None
        return f"preprod-c1.{resource.resource_id}.{resource.source_revision}.{resource.revision}"

    def resolve_scope(self, evidence, context, request: QueryRequest) -> Scope | None:
        manifest = self.manifest
        client = context.client
        if client is None or not manifest.permits(context) or request.config != manifest.config:
            return None
        query = request.query
        batch = coverage = None
        query_scopes = manifest.queries_for_application(client.subject)
        if query_scopes is None:
            query_scopes = manifest.query_scopes or None
        elif client.kind is not PrincipalKind.APPLICATION:
            return None
        if query_scopes is not None:
            key = (query.object_item, query.field_item, query.operation)
            allowed = next((item for item in query_scopes if item.key == key), None)
            if allowed is None:
                return None
            subjects, objects = allowed.subjects, allowed.objects
            batch, coverage = allowed.batch_ref, allowed.coverage_ref
        else:
            if query.object_item != manifest.count_object_item or query.field_item is not None:
                return None
            subjects, objects = manifest.subject_iris, ()
        if query.subject is not None and query.subject not in subjects:
            return None
        return Scope(
            request=request,
            context=context,
            scope_ref="preprod-c2-scope-v1",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
            subjects=subjects,
            objects=objects,
            batch_ref=batch,
            coverage_ref=coverage,
        )

    def record(self, evidence, event: AuditEvent) -> AuditReceipt:
        if type(event) is not AuditEvent:
            raise RuntimeError("invalid audit event")
        digest = sha256(event.model_dump_json().encode()).hexdigest()
        receipt = f"preprod-audit.{digest}"
        path = self.manifest.audit_file
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+", encoding="utf-8") as stream:
            if fcntl is not None:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            stream.write(json.dumps({
                "receipt": receipt,
                "event": event.model_dump(mode="json"),
            }, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            if fcntl is not None:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        return AuditReceipt(ref=receipt, event=event)

    def read_execution_references(self, evidence, version: AssetVersion):
        if self._queries is None:
            return None
        candidate = ExecutionEvidenceReferences(self._queries, None).read(evidence, version)
        if candidate is None or candidate.dependency.revision != self.manifest.dependency_revision:
            return None
        config_ref = ExecutionConfigRef(
            asset_id=self.manifest.config.key.asset_id,
            mapping_id=self.manifest.config.key.mapping_id,
            revision=self.manifest.config.revision,
            digest=self.manifest.config.digest,
        )
        return replace(candidate, config_ref=config_ref)

    def proof_ref(self, evidence, dependency: ConsumerDependency, version: AssetVersion):
        if self._compatibility is None:
            return None
        return self._compatibility.proof_ref(evidence, dependency, version)

    def check(self, evidence, dependency: ConsumerDependency, version: AssetVersion):
        if self._compatibility is None:
            return None
        return self._compatibility.check(evidence, dependency, version)

    def ready(self) -> None:
        try:
            self.stored_status(self.manifest.key)
        except C2Error as exc:
            raise RuntimeError("C2 runtime is not active") from exc
        response = httpx.post(
            self.manifest.endpoint,
            content=f"ASK {{ ?s a <{self.manifest.class_iri}> }}".encode(),
            headers={
                "Content-Type": "application/sparql-query",
                "Accept": "application/sparql-results+json",
            },
            timeout=3,
            trust_env=False,
            follow_redirects=False,
        )
        if response.status_code != 200 or not isinstance(response.json().get("boolean"), bool):
            raise RuntimeError("Ontop endpoint is unavailable")


class _FixedQuery:
    def __init__(self, query_id: str, query: Query):
        from cognitive_platform.domains.c_resources.c2_model import digest

        self.query_id = query_id
        self.digest = digest(query.model_dump(mode="json"))
        self.expected = (4,)


class _ExecutionReferencePort:
    def __init__(self, ports: PreprodC2Ports):
        self._ports = ports

    def read(self, evidence, version):
        return self._ports.read_execution_references(evidence, version)


class _DeploymentResolverPort:
    def __init__(self, ports: PreprodC2Ports):
        self._ports = ports

    def resolve(self, configuration, connection):
        return self._ports.resolve_deployment(configuration, connection)


class _ScopeAuthorityPort:
    def __init__(self, ports: PreprodC2Ports):
        self._ports = ports

    def resolve(self, evidence, context, request):
        return self._ports.resolve_scope(evidence, context, request)


class _CompatibilityLookup:
    def __init__(self, queries: C2CountQueries, dependency_revision: str):
        self._queries = queries
        self._dependency_revision = dependency_revision

    def find(self, evidence, dependency, version):
        if dependency.revision != self._dependency_revision:
            return None
        snapshot = self._queries.describe_context_snapshot(evidence, version)
        if snapshot is None or snapshot.dependency() != dependency:
            return None
        proof = "preprod-c2-compat." + dependency.revision[:32]
        return CompatibilityApproval(dependency, version, proof)


def _scalar_type(kind: str) -> str:
    value = str(kind).lower()
    if value in {"char", "varchar", "tinytext", "text", "mediumtext", "longtext", "enum", "set", "json"}:
        return "string"
    if value in {"tinyint", "smallint", "mediumint", "int", "integer", "bigint", "year"}:
        return "integer"
    if value in {"decimal", "numeric", "float", "double", "real"}:
        return "decimal"
    if value == "date":
        return "date"
    if value in {"datetime", "timestamp"}:
        return "dateTime"
    if value == "time":
        return "time"
    if value in {"bool", "boolean", "bit"}:
        return "boolean"
    return "unsupported"
