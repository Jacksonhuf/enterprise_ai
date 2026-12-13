#!/usr/bin/env python3
"""Prepare and activate one isolated, Ontop-backed A/B/C C2 asset."""

from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import subprocess
import sys
from uuid import uuid4

import httpx
import mysql.connector

from cognitive_platform.domains.a_assets import a123_mysql, a5_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a5_model import A5Error, Anchor, RelationStructure, Resource, candidate_digest
from cognitive_platform.domains.b_cognition.b1_model import Model, Version
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import CompatibilityProof
from cognitive_platform.domains.a_assets.a6_service import (
    B1LifecycleAdapter,
    LifecycleService,
    ReviewDecision,
    ReviewerAuthorization,
)
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_integration import FixedQuery
from cognitive_platform.domains.b_cognition import b1_mysql
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources import c1_mysql, c2_mysql
from cognitive_platform.domains.c_resources.c1_model import DataResource, DataSource, Relational
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_dependencies import ConnectionRef, PublicDependencies
from cognitive_platform.domains.c_resources.c2_model import (
    ActivationConfirmation,
    AuditReceipt,
    Binding,
    C2Error,
    ConfigRef,
    Limits,
    RuntimeKey,
    Query,
    QueryRequest,
    Scope,
)
from cognitive_platform.domains.c_resources.c2_obda import compile_config
from cognitive_platform.domains.c_resources.c2_ontop import Deployment, OntopAdapter
from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl, Grant
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext
from scripts.poc.abc_val.scenario import ASSET, COLUMNS, MAPPING_ID, OWNER, VERSION, iri, mapping
from scripts.poc.abc_val.replenishment_mapping import (
    REPLENISHMENT_MAPPING_ID,
    prepare_replenishment_mapping,
    publish_replenishment_mapping,
    register_replenishment_resources,
)
from cognitive_platform.preprod_c2 import QueryScope


ONTOP = Path("/opt/ontop")
MYSQL_TYPES = {
    "char": "string", "varchar": "string", "tinytext": "string", "text": "string",
    "mediumtext": "string", "longtext": "string", "enum": "string", "set": "string", "json": "string",
    "tinyint": "integer", "smallint": "integer", "mediumint": "integer", "int": "integer",
    "integer": "integer", "bigint": "integer", "year": "integer",
    "decimal": "decimal", "numeric": "decimal", "float": "decimal", "double": "decimal", "real": "decimal",
    "date": "date", "datetime": "dateTime", "timestamp": "dateTime", "time": "time",
    "bool": "boolean", "boolean": "boolean", "bit": "boolean",
}
LIMITS = Limits(timeout=8, rows=100, response_bytes=1_000_000, max_offset=10_000, scope_iris=100)
SOURCE_ID = "abc-val-business-source"
REPLENISHMENT_MODEL = Model("abc-val-replenishment", "supply-chain-replenishment")
RESOURCE_IDS = tuple("abc-" + table.replace("_", "-") for table in COLUMNS)


class SeedError(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise SeedError(code)


def env(name, default=""):
    value = os.getenv(name, default).strip()
    if not value:
        raise SeedError(f"{name}_REQUIRED")
    return value


def connect(database=None):
    return mysql.connector.connect(
        host=env("MYSQL_HOST", "127.0.0.1"),
        port=int(env("MYSQL_PORT", "3306")),
        database=database or env("MYSQL_DATABASE"),
        user=env("MYSQL_USER"),
        password=env("MYSQL_PASSWORD"),
        connection_timeout=5,
        read_timeout=10,
        write_timeout=10,
        allow_local_infile=False,
    )


class SeedSecurity:
    ACTIONS = frozenset({
        "a123.read", "a6.read", "a6.resolve", "a5.read", "a5.derive", "a5.create", "a5.revise",
        "a5.publish", "b1.read", "c1.read", "c1.register", "c2.read", "c2.query",
        "c2.prepare", "c2.provision", "c2.validate", "c2.activate",
    })

    def __init__(self, asset_id, business_database, *, replenishment=False, model_version=None):
        resource_ids = RESOURCE_IDS
        mapping_ids = (MAPPING_ID,)
        if replenishment:
            resource_ids += ("abc-replenishment-inventory", "abc-replenishment-bom-lines")
            mapping_ids += (REPLENISHMENT_MAPPING_ID,)
        user = Principal(PrincipalKind.USER, "preprod-c2-operator")
        application = Principal(PrincipalKind.APPLICATION, "preprod-c2-seed")
        self.evidence = object()
        self.context = SecurityContext(CallMode.DELEGATED, user, application, "preprod-c2-seed")
        self.scopes = {
            f"a1/asset/{asset_id}",
            OWNER.scope(),
            VERSION.scope(),
            VERSION.model.scope(),
            f"c1/source/{SOURCE_ID}",
            *(f"c1/resource/{resource_id}" for resource_id in resource_ids),
            *(f"a5/mapping/{mapping_id}" for mapping_id in mapping_ids),
        }
        self.business_database = business_database
        self.operator = self.evidence

        if model_version is not None:
            self.scopes.update((model_version.scope(), model_version.model.scope()))

    def authenticate(self, evidence):
        return self.context if evidence is self.evidence else None

    def grant(self, principal, request):
        if principal not in (self.context.user, self.context.client) or request.action not in self.ACTIONS:
            return None
        allowed = request.scope & self.scopes
        return Grant(principal, request.action, request.resource, frozenset(allowed)) if allowed else None

    def resolve(self, evidence, context, request):
        if evidence is not self.evidence or context != self.context:
            return None
        query = request.query
        if profiles := getattr(self, "query_scopes", None):
            profile = profiles.get((query.object_item, query.field_item, query.operation))
            if profile is None:
                return None
            subjects, objects = profile.subjects, profile.objects
        else:
            if query.object_item != "customer-order" or query.field_item is not None:
                return None
            subjects = tuple(sorted(iri("customer-order", row) for row in ("SO1001", "SO1002", "SO1003", "SO1004")))
            objects = ()
        if request.query.subject is not None and request.query.subject not in subjects:
            return None
        return Scope(
            request=request,
            context=context,
            scope_ref="preprod-c2-scope-v1",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
            subjects=subjects,
            objects=objects,
        )


class StructureProofs:
    def __init__(self, security, resources, database):
        self.security = security
        self.resources = resources
        self.database = database

    def read(self, evidence, resource):
        if (evidence is not self.security.evidence
                or resource not in self.resources.values()):
            return None
        with closing(connect()) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    """SELECT s.revision, r.revision, r.location
                         FROM c1_source s JOIN c1_resource r ON r.source_id=s.source_id
                        WHERE s.source_id=%s AND r.resource_id=%s""",
                    (SOURCE_ID, resource.resource_id),
                )
                row = cursor.fetchone()
                if row is None:
                    return None
                source_revision, revision, location = row
                if (source_revision, revision) != (resource.source_revision, resource.revision):
                    return None
                location = json.loads(location) if isinstance(location, str) else location
                cursor.execute(
                    """SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS
                        WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION""",
                    (location["database"], location["object_name"]),
                )
                columns = tuple((name, MYSQL_TYPES.get(kind.lower(), "unsupported")) for name, kind in cursor.fetchall())
            finally:
                cursor.close()
        if not columns or any(kind == "unsupported" for _, kind in columns):
            return None
        return RelationStructure(
            source_id=SOURCE_ID,
            source_revision=resource.source_revision,
            resource_id=resource.resource_id,
            revision=resource.revision,
            database=location["database"],
            table=location["object_name"],
            columns=columns,
        )

    def resource(self, evidence, resource):
        return f"preprod-c1.{resource.resource_id}.{resource.source_revision}.{resource.revision}" if self.read(
            evidence, resource
        ) else None

    def is_available(self, evidence, resource_ref):
        resource = next((value for value in self.resources.values()
                         if value.resource_id == resource_ref.resource_id), None)
        return resource is not None and self.read(evidence, resource) is not None


class Audit:
    def __init__(self, path):
        self.path = path

    def record(self, evidence, event):
        ref = "preprod-audit." + sha256(event.model_dump_json().encode()).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"receipt": ref, "event": event.model_dump(mode="json")}, sort_keys=True) + "\n")
        return AuditReceipt(ref=ref, event=event)


class Confirmation:
    def verify(self, evidence, config, expected_current, confirmation):
        if confirmation != "preprod-c2-activate":
            return None
        return ActivationConfirmation(
            config=config,
            expected_current=expected_current,
            actor_ref="preprod-c2-operator",
            confirmation_ref="preprod-c2-activation-approval",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )


class Reviewer:
    def __init__(self, evidence_ref):
        self.evidence_ref = evidence_ref

    def verify(self, claim):
        return ReviewerAuthorization(claim, ReviewDecision.ALLOW, self.evidence_ref)


class Deployments:
    def __init__(self, endpoint, binding):
        self.endpoint = endpoint
        self.binding = binding
        self.connection = None
        self.config = None

    def bind(self, config, connection):
        self.config, self.connection = config, connection

    def resolve(self, config, connection):
        if config.ref != self.config or connection != self.connection:
            return None
        return Deployment(self.binding, self.endpoint, config.obda_digest, config.ontology_digest,
                          config.dependencies.connection_digest)


def register_resources(c1, evidence, business_database):
    source = DataSource(SOURCE_ID, "MYSQL", "ABC-VAL business data",
                        env("MYSQL_HOST", "127.0.0.1"), int(env("MYSQL_PORT", "3306")), "ABC_ONTOP_READONLY")
    current = c1.list_sources(evidence, (SOURCE_ID,))
    source_revision = current[0]["revision"] if current else c1.register_source(evidence, source)
    resources = {}
    for table in COLUMNS:
        resource_id = "abc-" + table.replace("_", "-")
        resource = DataResource(resource_id, SOURCE_ID, table,
                                Relational(business_database, table, "TABLE", "REFERENCED"))
        current = c1.list_resources(evidence, (resource_id,), source_ids=(SOURCE_ID,))
        revision = current[0]["revision"] if current else c1.register_resource(evidence, resource)
        resources[table] = Resource(
            resource_id=resource_id, source_id=SOURCE_ID,
            source_revision=source_revision, revision=revision,
        )
    return resources


def build_services(security, proofs, approvals, deployments, audit):
    providers = dict(identity_provider=security, policy_provider=security)
    b1 = B1Service(b1_mysql.MySQLRepository(connect), **providers)
    c1 = C1Service(c1_mysql.MySQLRepository(connect), **providers)
    a5 = A5Service(a5_mysql.MySQLRepository(connect), b1=b1, c1=c1, structure=proofs, **providers)
    assets = AssetService(a123_mysql.MySQLRepository(connect),
                          ProfessionalSources(b1=b1, c1=c1, a5=a5), directory=security, **providers)
    lifecycle = LifecycleService(a6_mysql.MySQLRepository(connect), assets, approvals, **providers)
    c2 = C2Service(
        c2_mysql.MySQLRuntimeRepository(connect),
        dependencies=PublicDependencies(a5=a5, b1=b1, c1=c1, a6=lifecycle, approvals=approvals,
                                        readiness=proofs),
        ontop=OntopAdapter(deployments, LIMITS),
        access=AccessControl(security, security),
        identities=security,
        confirmations=Confirmation(),
        scopes=security,
        audit=audit,
        limits=LIMITS,
    )
    return b1, c1, a5, assets, lifecycle, c2


def prepared_inputs(model):
    with closing(connect()) as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(
                """SELECT a.asset_id, a.object_id, a.domain_key, l.professional_version,
                          l.version_digest, l.revision, l.review_ref, l.asset_status
                     FROM a1_asset a JOIN a6_asset_lifecycle_event l ON l.asset_id=a.asset_id
                    WHERE a.object_type='MODEL' AND a.domain_key=%s AND a.object_id=%s
                    ORDER BY l.revision DESC LIMIT 1""",
                (model.domain, model.model),
            )
            row = cursor.fetchone()
        finally:
            cursor.close()
    require(row is not None and row[-1] == "EFFECTIVE", "ACTIVE_ASSET_NOT_FOUND")
    return row[:-1]


def prepare(args):
    business_database = env("BUSINESS_DATABASE", "Ontology_Demo_Database")
    replenishment = getattr(args, "replenishment", False)
    model = REPLENISHMENT_MODEL if replenishment else VERSION.model
    asset_id, _, _, version, digest, lifecycle_revision, review_ref = prepared_inputs(model)
    model_version = Version(model, version)
    identity_anchor = Anchor(domain=model.domain, model=model.model, version=version,
                             digest=digest) if replenishment else None
    mapping_id = REPLENISHMENT_MAPPING_ID if replenishment else MAPPING_ID
    export_bundle = not replenishment or args.reviewed_digest is not None
    ontop_user = env("ONTOP_USER") if export_bundle else None
    if replenishment and export_bundle:
        require(args.expected_revision is not None and args.expected_generation is not None,
                "REVIEWED_REVISION_AND_GENERATION_REQUIRED")
    security = SeedSecurity(asset_id, business_database, replenishment=replenishment,
                            model_version=model_version)
    c1 = C1Service(c1_mysql.MySQLRepository(connect), identity_provider=security, policy_provider=security)
    resources = register_resources(c1, security.operator, business_database)
    if replenishment:
        inventory, bom_lines = register_replenishment_resources(
            c1, security.operator, source_id=SOURCE_ID, database=business_database)
        resources.update(inventory=inventory, bom_lines=bom_lines)
    proofs = StructureProofs(security, resources, business_database)
    approvals = B1LifecycleAdapter(
        B1Service(b1_mysql.MySQLRepository(connect), identity_provider=security, policy_provider=security),
        reviewer_verifier=Reviewer(review_ref),
    )
    endpoints = Path(args.bundle_dir)
    audit = Audit(Path(args.audit_file))
    deployments = Deployments(args.ontop_endpoint, None)
    b1, c1, a5, assets, lifecycle, c2 = build_services(
        security, proofs, approvals, deployments, audit
    )
    package = b1.read_package(security.operator, model_version)
    require(package["digest"] == digest, "ACTIVE_ASSET_VERSION_MISMATCH")
    if replenishment:
        if args.reviewed_digest is None:
            snapshot = prepare_replenishment_mapping(
                a5, security.operator, inventory, bom_lines,
                expected_revision=args.expected_revision, identity_anchor=identity_anchor,
            )
            print(json.dumps({"status": "MAPPING_CANDIDATE", "mapping_id": mapping_id,
                              "revision": snapshot.revision,
                              "digest": candidate_digest(snapshot.candidate)}, sort_keys=True))
            return
        require(args.expected_revision is not None and args.expected_generation is not None,
                "REVIEWED_REVISION_AND_GENERATION_REQUIRED")
        release = a5.get_formal_revision(security.operator, mapping_id)
        if (release is None or release.revision != args.expected_revision
                or release.status != "PUBLISHED"):
            publish_replenishment_mapping(
                a5, security.operator, revision=args.expected_revision,
                expected_digest=args.reviewed_digest, expected_generation=args.expected_generation,
            )
        else:
            snapshot = a5.get(security.operator, mapping_id, revision=args.expected_revision)
            require(candidate_digest(snapshot.candidate) == args.reviewed_digest, "REVIEWED_DIGEST_MISMATCH")
            require(release.generation == args.expected_generation + 1, "REVIEWED_GENERATION_MISMATCH")
    else:
        candidate = mapping(package, resources)
        try:
            snapshot = a5.get(security.operator, mapping_id)
        except A5Error as exc:
            if exc.code != "NOT_FOUND":
                raise
            snapshot = a5.create(security.operator, mapping_id, candidate)
        release = a5.get_formal_revision(security.operator, mapping_id)
        if release is None or release.revision != snapshot.revision or release.status != "PUBLISHED":
            a5.publish(security.operator, mapping_id, snapshot.revision,
                       expected_generation=release.generation if release else 0)
    key = RuntimeKey(asset_id=asset_id, mapping_id=mapping_id)
    current = c2.prepare_runtime_config(security.operator, key)
    ref = current.ref
    config = c2.export_candidate(security.operator, ref)
    endpoints.mkdir(parents=True, exist_ok=True)
    (endpoints / "mapping.obda").write_bytes(config.obda.encode())
    (endpoints / "ontology.ttl").write_bytes(config.ontology)
    (endpoints / "ontop.properties").write_text(
        "\n".join((
            f"jdbc.url=jdbc:mysql://{env('MYSQL_HOST', '127.0.0.1')}:{env('MYSQL_PORT', '3306')}/{business_database}"
            "?allowLoadLocalInfile=false",
            "jdbc.driver=com.mysql.cj.jdbc.Driver",
            f"jdbc.user={ontop_user}",
            "ontop.applicationName=abc-val-c2",
        )) + "\n",
        encoding="utf-8",
    )
    state = {
        "asset_id": asset_id,
        "mapping_id": mapping_id,
        "config": ref.model_dump(mode="json"),
        "connection": {
            "source_id": SOURCE_ID,
            "source_revision": resources["customer_orders"].source_revision,
            "host": env("MYSQL_HOST", "127.0.0.1"),
            "port": int(env("MYSQL_PORT", "3306")),
            "credential_ref": "ABC_ONTOP_READONLY",
        },
        "business_database": business_database,
        "lifecycle_revision": lifecycle_revision,
        "model_version": version,
        "review_ref": review_ref,
        "ontop_endpoint": args.ontop_endpoint,
    }
    state_path = Path(args.state_file)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(json.dumps({"status": "READY_FOR_ONTOP", "config": state["config"]}, sort_keys=True))


def probe_ontop_scope(configuration, scoped, endpoint, *, transport=None):
    """Validate the actual row shape and scope using the same compiler as C2."""
    query = scoped.request.query
    url = urlsplit(endpoint)
    require(url.scheme == "http" and url.hostname in ("127.0.0.1", "::1", "localhost")
            and url.path == "/sparql" and url.username is None and url.password is None
            and not url.query and not url.fragment, "ONTOP_SCOPE_PROBE_REQUIRES_LOOPBACK")
    compiled = compile_query(configuration, query, scoped, LIMITS)
    field = next((term for term in configuration.terms if term.item == query.field_item), None)
    edge = field is not None and field.target is not None
    with httpx.Client(timeout=8, trust_env=False, follow_redirects=False, transport=transport) as client:
        response = client.post(endpoint, content=compiled.sparql.encode(), headers={
            "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json",
        })
        response.raise_for_status()
        rows = normalize(response.json(), compiled, edge=edge)
    C2Service._verify_result_scope(scoped, compiled, rows)
    return rows


def activate(args):
    state = json.loads(Path(args.state_file).read_text(encoding="utf-8"))
    config = ConfigRef.model_validate(state["config"])
    mapping_id = config.key.mapping_id
    require(state["mapping_id"] == mapping_id and state["asset_id"] == config.key.asset_id
            and mapping_id in (MAPPING_ID, REPLENISHMENT_MAPPING_ID), "ACTIVATION_MAPPING_MISMATCH")
    replenishment = mapping_id == REPLENISHMENT_MAPPING_ID
    if replenishment:
        require(args.ontop_endpoint == state["ontop_endpoint"] == "http://127.0.0.1:18731/sparql",
                "REPLENISHMENT_REQUIRES_ISOLATED_ONTOP")
        require(args.scope_file is not None, "REPLENISHMENT_SCOPE_FILE_REQUIRED")
        require(Path(args.manifest_file).resolve() not in (
            Path("/opt/cognara/manifest.json"), Path("/opt/cognara/abc-c2-runtime/manifest.json"),
        ), "REPLENISHMENT_REQUIRES_SEPARATE_MANIFEST")
        queries = json.loads(Path(args.scope_file).read_text(encoding="utf-8"))
        require(type(queries) is list and 0 < len(queries) <= 32, "INVALID_REPLENISHMENT_SCOPE")
        profiles = [QueryScope.load(query) for query in queries]
        by_key = {profile.key: profile for profile in profiles}
        required = {
            ("customer-order", None, "COUNT"), ("customer-order", "orders", "LIST"),
            ("finished-item", "finished-item.bom", "LIST"),
            ("bom-line", "bom-line.quantity_per", "LIST"),
            ("bom-line", "bom-line.scrap_factor", "LIST"),
            ("stock-quantity", "stock-quantity.available_qty", "LIST"),
        }
        require(len(by_key) == len(profiles) and required <= by_key.keys(), "INCOMPLETE_REPLENISHMENT_SCOPE")
    tenant, consumer_user, consumer_app = (env("PREPROD_TENANT_ID", "3"),
                                          env("PREPROD_USER_ID"), env("PREPROD_APPLICATION_ID"))
    connection_data = state["connection"]
    connection = ConnectionRef(
        connection_data["source_id"], connection_data["source_revision"], connection_data["host"],
        connection_data["port"], connection_data["credential_ref"],
    )
    business_database = state["business_database"]
    model_version = (Version(REPLENISHMENT_MODEL, state["model_version"])
                     if replenishment and "model_version" in state else VERSION)
    security = SeedSecurity(state["asset_id"], business_database, replenishment=replenishment,
                            model_version=model_version)
    c1 = C1Service(c1_mysql.MySQLRepository(connect), identity_provider=security, policy_provider=security)
    resources = register_resources(c1, security.operator, business_database)
    if replenishment:
        inventory, bom_lines = register_replenishment_resources(
            c1, security.operator, source_id=SOURCE_ID, database=business_database)
        resources.update(inventory=inventory, bom_lines=bom_lines)
        security.query_scopes = by_key
    proofs = StructureProofs(security, resources, business_database)
    b1 = B1Service(b1_mysql.MySQLRepository(connect), identity_provider=security, policy_provider=security)
    approvals = B1LifecycleAdapter(b1, reviewer_verifier=Reviewer(state["review_ref"]))
    audit = Audit(Path(args.audit_file))
    binding = Binding(
        config=config,
        validation_ref="preprod-ontop-validation",
        instance_ref=f"ontop-{args.ontop_endpoint.rsplit(':', 1)[-1].split('/')[0]}",
        ontop_version="5.5.0",
        readonly_identity_ref=connection.credential_ref,
        scope_proof_ref="preprod-c2-scope-v1",
    )
    deployments = Deployments(args.ontop_endpoint, binding)
    deployments.bind(config, connection)
    _, _, _, _, lifecycle, c2 = build_services(security, proofs, approvals, deployments, audit)
    candidate_status = c2.get_runtime_status(security.operator, config.key, ref=config)
    if candidate_status.status == "ACTIVE":
        # Export is intentionally unavailable after activation. Rebuild from the
        # current dependencies and use it only if it matches the active bundle.
        observed = c2._observe(security.operator, config.key)
        configuration = compile_config(observed, config.revision)
        require(configuration.ref == config and candidate_status.binding == binding,
                "ACTIVE_DEPLOYMENT_MISMATCH")
    else:
        configuration = c2.export_candidate(security.operator, config)
    if candidate_status.status == "PREPARED":
        validated = c2.validate_runtime_config(security.operator, config)
        active = None
    elif candidate_status.status == "VALIDATED":
        validated, active = candidate_status, None
    elif candidate_status.status == "ACTIVE":
        validated, active = candidate_status, candidate_status
    else:
        raise SeedError("C2_CONFIG_NOT_CANDIDATE")
    query = Query(object_item="customer-order", operation="COUNT")
    proof_queries = [query]
    if replenishment:
        proof_queries.extend(Query(object_item=profile.object_item, operation=profile.operation,
                                   field_item=profile.field_item)
                             for profile in profiles if profile.key != ("customer-order", None, "COUNT"))
    for index, proof_query in enumerate(proof_queries):
        scoped = security.resolve(security.evidence, security.context, QueryRequest(
            config=config, call_id=f"preprod-scope-proof-{index}", query=proof_query))
        require(scoped is not None, "SCOPE_PROOF_MISSING")
        rows = probe_ontop_scope(configuration, scoped, args.ontop_endpoint)
        if proof_query.operation == "COUNT":
            require(len(rows) == 1 and int(rows[0]["count"].value) == len(scoped.subjects),
                    "SCOPE_PROOF_MISMATCH")
        else:
            require(0 < len(rows) <= LIMITS.rows, "SCOPE_PROOF_EMPTY_OR_TRUNCATED")
    count_scope = security.resolve(security.evidence, security.context, QueryRequest(
        config=config, call_id="preprod-count", query=query))
    expected_count = len(count_scope.subjects)
    if active is None:
        previous = None
        try:
            current_status = c2.get_runtime_status(security.operator, validated.ref.key)
        except C2Error as exc:
            if exc.code not in ("CONFIG_NOT_ACTIVE", "CONFIG_NOT_FOUND"):
                raise
            current_status = None
        if current_status is not None:
            previous = current_status.ref
        active = c2.activate_runtime_config(
            security.operator, validated.ref, expected_current=previous,
            confirmation="preprod-c2-activate",
        )
    result = c2.execute_semantic_query(
        security.operator,
        QueryRequest(config=active.ref, call_id="preprod-count",
                     query=Query(object_item="customer-order", operation="COUNT")),
    )
    require(len(result.rows) == 1 and result.rows[0]["count"].value == str(expected_count), "C2_QUERY_MISMATCH")
    fixed = FixedQuery("abc-val-order-count", __import__(
        "cognitive_platform.domains.c_resources.c2_model", fromlist=["digest"]
    ).digest(query.model_dump(mode="json")), (expected_count,))

    class Provider:
        def get_runtime_status(self, evidence, key, *, ref=None):
            return c2.get_runtime_status(evidence, key, ref=ref)

        def execute_semantic_query(self, evidence, request):
            return c2.execute_semantic_query(evidence, request)

    version = lifecycle.get_lifecycle(security.operator, state["asset_id"]).version
    snapshot = C2CountQueries(Provider(), active.ref.key, fixed, query).describe_context_snapshot(
        security.operator, version
    )
    require(snapshot is not None, "C2_DEPENDENCY_PROJECTION_FAILED")
    dependency = snapshot.dependency()
    manifest = {
        "asset_id": state["asset_id"],
        "mapping_id": mapping_id,
        "query_id": "abc-val-order-count",
        "config": active.ref.model_dump(mode="json"),
        "binding": binding.model_dump(mode="json"),
        "endpoint": args.ontop_endpoint,
        "connection": connection_data,
        "dependency_revision": dependency.revision,
        "scope": {
            "tenant_id": tenant,
            "users": [consumer_user],
            "applications": [consumer_app],
            "subject_iris": list(count_scope.subjects),
            **({"queries": queries} if replenishment else {}),
        },
        "audit_file": str(Path(args.audit_file)),
        "class_iri": "urn:enterprise-cognitive-platform:supply-chain#CustomerOrder",
    }
    manifest_path = Path(args.manifest_file)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"status": "ACTIVE", "config": manifest["config"],
                      "query_count": expected_count, "validated_query_shapes": len(proof_queries)}, sort_keys=True))


def on_top_prepare(args):
    common = ["-m", "mapping.obda", "-t", "ontology.ttl", "-p", "ontop.properties"]
    command = [
        "java", "-Xmx512m",
        "-cp", str(ONTOP / "lib/*") + ":" + str(ONTOP / "jdbc/*"),
        "it.unibz.inf.ontop.cli.Ontop", "validate", *common,
    ]
    result = subprocess.run(command, cwd=args.bundle_dir, capture_output=True, timeout=90)
    require(result.returncode == 0 and b"Validation completed" in result.stdout + result.stderr,
            "ONTOP_VALIDATION_FAILED")
    print("ONTOP_VALIDATION=PASS")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "activate"):
        command = sub.add_parser(name)
        command.add_argument("--bundle-dir", required=True)
        command.add_argument("--state-file", required=True)
        command.add_argument("--manifest-file", default="/opt/cognara/abc-c2-runtime/manifest.json")
        command.add_argument("--ontop-endpoint", default="http://127.0.0.1:18730/sparql")
        command.add_argument("--audit-file", default="/opt/cognara/abc-c2-runtime/audit.jsonl")
    prepare_command = sub.choices["prepare"]
    prepare_command.add_argument("--replenishment", action="store_true")
    prepare_command.add_argument("--expected-revision", type=int)
    prepare_command.add_argument("--reviewed-digest")
    prepare_command.add_argument("--expected-generation", type=int)
    sub.choices["activate"].add_argument("--scope-file")
    validate = sub.add_parser("validate-ontop")
    validate.add_argument("--bundle-dir", required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args)
        elif args.command == "activate":
            activate(args)
        else:
            on_top_prepare(args)
    except (SeedError, C2Error) as exc:
        print(str(getattr(exc, "code", exc)), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
