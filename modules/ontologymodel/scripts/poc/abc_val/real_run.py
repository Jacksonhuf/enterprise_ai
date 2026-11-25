"""Run the approved ABC-VAL real chain from a local, masked DBA console."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from getpass import GetPassWarning, getpass
from hashlib import sha256
from pathlib import Path
from threading import Barrier
from traceback import extract_tb
import json
import re
import sys
import warnings
from uuid import uuid4

import mysql.connector
import httpx

from backend.tests.fixtures.abc_val import (
    Audit, Compatibility, CountAuthorizer, Intents, ResourceProofs, Security, LIMITS,
    bootstrap_facts,
)
from cognitive_platform.a5_publish_enable import PublicationConfirmations, PublishAndEnableService
from cognitive_platform.be08_a4 import ExecutionEvidenceReferences
from cognitive_platform.be08_c2 import C2CountQueries
from cognitive_platform.be08_evidence import EvidenceReader, MySQLEvidenceStore
from cognitive_platform.be08_integration import CompatibilityApproval, ExactCompatibility, FixedQuery, IntegrationError, IntegrationService
from cognitive_platform.domains.a_assets import a123_mysql, a5_mysql, a6_mysql
from cognitive_platform.domains.a_assets.a123_service import AssetService
from cognitive_platform.domains.a_assets.a123_sources import ProfessionalSources
from cognitive_platform.domains.a_assets.a4_model import A4Error, ContextLevel
from cognitive_platform.domains.a_assets.a4_service import A4Service
from cognitive_platform.domains.a_assets.a5_model import A5Error
from cognitive_platform.domains.a_assets.a5_service import A5Service
from cognitive_platform.domains.a_assets.a6_model import LifecycleStatus, ProfessionalVersion
from cognitive_platform.domains.a_assets.a6_service import B1LifecycleAdapter, LifecycleService, ReviewClaim, ReviewDecision, ReviewerAuthorization
from cognitive_platform.domains.b_cognition import b1_mysql
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.c_resources import c1_mysql, c2_mysql
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.c_resources.c2_dependencies import PublicDependencies
from cognitive_platform.domains.c_resources.c2_model import C2Error, Query, QueryRequest, RuntimeKey, digest
from cognitive_platform.domains.c_resources.c2_query import compile_query, normalize
from cognitive_platform.domains.c_resources.c2_service import C2Service
from cognitive_platform.domains.g_governance.access_control import AccessControl
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.poc.abc_val.real_database import (
    DDL, FACTS, HOST, META, PORT, ROLES, UUID, GateError, connect, initialize, lock_created, preflight, require,
    rows, verified_inputs,
)
from scripts.poc.abc_val.real_ontop import FailureProbe, RealEndpoint, check_components
from scripts.poc.abc_val.scenario import (
    ASSET, COLUMNS, MAPPING_ID, OWNER, ROOT, VERSION, iri, mapping, publish_request, register_model, register_resources,
)


PLACES = (("CUST_KEY_01", "SO1002"), ("CUST_STD_01", "SO1003"),
          ("CUST_STD_02", "SO1004"), ("CUST_VIP_01", "SO1001"))
ORDERS = (("SO1001", "FG_A100"), ("SO1002", "FG_A100"), ("SO1003", "FG_B200"), ("SO1004", "FG_C300"))
SQL_TYPES = {"string": "varchar", "date": "date", "decimal": "decimal"}
RUN_PARENT = ROOT / ".tmp"


def now():
    return datetime.now(UTC)


def rejects(error, fn, *codes):
    try:
        fn()
    except error as exc:
        value = getattr(exc, "code", type(exc).__name__)
        require(not codes or value in codes, "UNEXPECTED_REJECTION")
        return value
    raise GateError("EXPECTED_REJECTION_MISSING")


def verify_facts(factory):
    observed = {}
    with closing(factory("readback", FACTS)()) as conn, closing(conn.cursor()) as cursor, closing(
        bootstrap_facts()
    ) as reference:
        for table, columns in COLUMNS.items():
            key = columns[0][0]
            sql = f"SELECT {', '.join(name for name, _ in columns)} FROM {table} ORDER BY {key}"
            actual = rows(cursor, sql)
            normalized = [tuple(date.isoformat() if hasattr(date, "isoformat") else date for date in row)
                          for row in actual]
            require(normalized == reference.execute(sql).fetchall(), "FIXTURE_CONTENT_MISMATCH")
            observed[table] = {"rows": len(observed_rows := normalized), "digest": digest(
                [[str(value) for value in row] for row in observed_rows]
            )}
        keys = rows(cursor, "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                            "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = %s", (FACTS,))
        expected = {(table, columns[0][0], None, None) for table, columns in COLUMNS.items()}
        expected |= {("customer_orders", "customer_id", "customers", "customer_id"),
                     ("customer_orders", "item_id", "finished_items", "item_id")}
        require(set(keys) == expected, "FACT_KEYS_MISMATCH")
    return observed


class DatabaseProofs(ResourceProofs):
    def __init__(self, c1, resources, connect_read):
        super().__init__(c1, FACTS, resources)
        self.connect_read = connect_read

    def read(self, evidence, resource):
        structure = super().read(evidence, resource)
        if structure is None:
            return None
        table = self.tables[resource.resource_id]
        with closing(self.connect_read()) as db, closing(db.cursor()) as cursor:
            schema = rows(cursor, "SELECT TABLE_TYPE FROM information_schema.TABLES "
                                  "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s", (FACTS, table))
            actual = rows(cursor, "SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE FROM information_schema.COLUMNS "
                                   "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s ORDER BY ORDINAL_POSITION", (FACTS, table))
            expected = [(name, SQL_TYPES[kind], "NO") for name, kind in COLUMNS[table]]
            if schema != [("BASE TABLE",)] or actual != expected:
                return None
            rows(cursor, f"SELECT 1 FROM {FACTS}.{table} LIMIT 1")
        return structure


class RunSecurity(Security):
    def resolve(self, evidence, context, request):
        scope = super().resolve(evidence, context, request)
        if scope is None:
            return None
        return replace(scope, expires_at=now() + timedelta(minutes=5))


class RealScenario:
    def __init__(self, factory, endpoint, progress, *, reconcile=False, existing_asset=None, security=None):
        self.factory, self.endpoint = factory, endpoint
        self.security = security if security is not None else RunSecurity()
        self.operator, self.vip, self.key = (self.security.evidence[name] for name in ("operator", "vip", "key"))
        providers = dict(identity_provider=self.security, policy_provider=self.security)
        self.access = AccessControl(self.security, self.security)
        self.b1 = B1Service(b1_mysql.MySQLRepository(factory("b1")), **providers)
        self.c1 = C1Service(c1_mysql.MySQLRepository(factory("c1")), **providers)
        progress("C1_METADATA")
        self.resources = register_resources(self.c1, self.operator, database=FACTS, host=HOST, port=PORT,
                                            credential_ref="ABCVAL_ONTOP", reconcile=reconcile,
                                            existing_only=existing_asset is not None)
        self.proofs = DatabaseProofs(self.c1, self.resources, factory("ontop", FACTS))
        self.mapping_repo = a5_mysql.MySQLRepository(factory("a5"))
        self.a5 = A5Service(self.mapping_repo, b1=self.b1, c1=self.c1, structure=self.proofs, **providers)
        self.assets = AssetService(a123_mysql.MySQLRepository(factory("a123")),
                                  ProfessionalSources(b1=self.b1, c1=self.c1, a5=self.a5), directory=self, **providers)
        self.approval = B1LifecycleAdapter(self.b1, reviewer_verifier=self)
        self.registry = Compatibility()
        self.compatibility = ExactCompatibility(self.registry)
        self.lifecycle = LifecycleService(a6_mysql.MySQLRepository(factory("a6")), self.assets, self.approval,
                                          compatibility=self.compatibility, **providers)
        progress("B1_A123")
        if existing_asset is None:
            self.package, self.asset = register_model(self.b1, self.assets, self.operator, reconcile=reconcile)
        else:
            self.asset = self.assets.find_by_professional_ref(self.operator, ASSET)
            require(self.asset == existing_asset, "CHECKPOINT_ASSET_MISMATCH")
            self.package = self.b1.read_package(self.operator, VERSION)
        review = self.package["reviews"][-1]
        self.review = ReviewClaim(ProfessionalVersion(ASSET, VERSION.version), self.package["digest"],
                                  review["revision"], review["created_at"])
        self.security.allowed_scopes.add(f"a1/asset/{self.asset}")
        progress("A6_LIFECYCLE")
        self.event = self.lifecycle.get_lifecycle(self.operator, self.asset) if reconcile or existing_asset else None
        if self.event is None and existing_asset is None:
            self.event = self.lifecycle.activate(self.operator, self.asset, self.review.key, expected_revision=0,
                                                 reason="ABC-VAL isolated technical validation")
        require(self.event is not None and self.event.status == LifecycleStatus.EFFECTIVE and self.event.revision == 1
                and self.event.version.key == self.review.key and self.event.version.digest == self.package["digest"],
                "LIFECYCLE_CHECKPOINT_MISMATCH")
        progress("C2_BINDING")
        self.mapping = mapping(self.package, self.resources)
        self.audit, self.intents = Audit(), Intents(self.security)
        self.adapter = FailureProbe(endpoint, LIMITS)
        confirmations = PublicationConfirmations(self.security)
        self.c2 = C2Service(c2_mysql.MySQLRuntimeRepository(factory("c2")), dependencies=PublicDependencies(
            a5=self.a5, b1=self.b1, c1=self.c1, a6=self.lifecycle, approvals=self.approval, readiness=self.proofs,
        ), ontop=self.adapter, access=self.access, identities=self.security, confirmations=confirmations,
            scopes=self.security, audit=self.audit, limits=LIMITS)
        endpoint.c2 = self.c2
        endpoint.prove_scope = self.prove_candidate_scope
        self.journal = a5_mysql.MySQLPublicationJournal(self.mapping_repo)
        self.publisher = PublishAndEnableService(self.a5, self.c2, intents=self.intents, identities=self.security,
                                                journal=self.journal, provisioner=endpoint,
                                                confirmations=confirmations)

    def eligible(self, evidence, subject):
        return evidence is self.operator and subject == OWNER

    def verify(self, claim):
        if claim == self.review:
            return ReviewerAuthorization(claim, ReviewDecision.ALLOW, "abcval-test-review")
        return ReviewerAuthorization(claim, ReviewDecision.UNKNOWN)

    def asset_ids(self, evidence, view):
        return (self.asset,) if evidence in (self.operator, self.vip, self.key) else ()

    def draft(self, mapping_id):
        self.security.allowed_scopes.add(f"a5/mapping/{mapping_id}")
        return self.a5.create(self.operator, mapping_id, self.mapping)

    def publish(self, draft, generation):
        key = RuntimeKey(asset_id=self.asset, mapping_id=draft.mapping_id)
        request = publish_request(self.c2, self.operator, key, draft, generation, now() + timedelta(minutes=20))
        token = self.intents.register_click(self.operator, request)
        result = self.publisher.execute(self.operator, token)
        require(self.publisher.get_status(self.operator, request.operation_id) == result, "PUBLISH_READBACK_MISMATCH")
        return result, token

    def query(self, ref, principal, item, field=None, **options):
        request = QueryRequest(config=ref, call_id=uuid4().hex, query=Query(object_item=item, field_item=field, **options))
        return self.c2.execute_semantic_query(principal, request)

    def prove_candidate_scope(self, config, url):
        # The private candidate is probed before asking C2 to validate and
        # activate. The subsequent application queries use C2, independently.
        proof = {}
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=8) as client:
            for label, principal, customer, order, quantity in (
                ("vip", self.vip, "CUST_VIP_01", "SO1001", 180),
                ("key", self.key, "CUST_KEY_01", "SO1002", 200),
            ):
                cases = (*query_cases(customer, order), (
                    "quantity", "customer-order", "customer-order.quantity", {}, None, (order,), ("order_id",),
                ))
                for case, item, field, options, expected, bounds, columns in cases:
                    shape = Query(object_item=item, field_item=field, **options)
                    request = QueryRequest(config=config.ref, call_id=uuid4().hex, query=shape)
                    scope = self.security.resolve(principal, self.security.authenticate(principal), request)
                    compiled = compile_query(config, shape, scope, LIMITS)
                    response = client.post(url, content=compiled.sparql.encode(), headers={
                        "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json",
                        "Accept-Encoding": "identity", "Cache-Control": "no-store",
                    })
                    response.raise_for_status()
                    parsed = normalize(response.json(), compiled, edge=case in ("places", "orders"))
                    actual = tuple(tuple(row[column].value for column in compiled.columns) for row in parsed)
                    if case == "quantity":
                        require(len(actual) == 1 and actual[0][0] == iri("customer-order", order)
                                and Decimal(actual[0][1]) == quantity, "CANDIDATE_RESULT_MISMATCH")
                    else:
                        require(actual == expected, "CANDIDATE_RESULT_MISMATCH")
                    sql = self.endpoint.query_sql(request, scope, LIMITS)
                    if sql is None or not direct_sql_bounds(sql, bounds, columns, count=case == "count"):
                        raise C2Error("ABCVAL_SCOPE_SQL_PROOF_UNAVAILABLE")
                    proof[f"{label}.{case}"] = sha256(sql.encode()).hexdigest()
        return proof

    def count_queries(self, ref):
        count = Query(object_item="customer-order", operation="COUNT")
        fixed = FixedQuery("abc-vip-order-count", digest(count.model_dump(mode="json")), (1,))
        return fixed, C2CountQueries(self.c2, ref.key, fixed, count)

    def be08(self, ref, *, writer_role="be08", context_only=False):
        fixed, queries = self.count_queries(ref)
        reader = EvidenceReader(MySQLEvidenceStore(self.factory("readback")), self.access)
        integration = IntegrationService(
            self.assets, self.lifecycle, self.a5, query=fixed, writer=MySQLEvidenceStore(self.factory(writer_role)),
            compatibility=self.compatibility, availability=self.proofs,
            authorizer=CountAuthorizer(self.access, self.security, queries), queries=queries,
        )
        snapshot = (queries.describe_context_snapshot(self.vip, self.event.version) if context_only
                    else integration.describe_dependencies(self.vip, self.asset, ref.key.mapping_id))
        require(snapshot is not None, "BE08_CONFIGURATION_UNAVAILABLE")
        dependency = snapshot.dependency()
        self.registry.approved[dependency, snapshot.asset] = CompatibilityApproval(
            dependency, snapshot.asset, "abcval-test-compatibility",
        )
        self.security.allowed_scopes.update({f"c2/config/{snapshot.configuration.config_id}",
                                             f"c2/query/{fixed.query_id}",
                                             f"a4/dependency/{dependency.resource}/{dependency.object_id}/{dependency.revision}"})
        return integration, reader, snapshot


def values(result, *columns):
    return tuple(tuple(row[column].value for column in columns) for row in result.rows)


def edges(rows, subject, target):
    return tuple((iri(subject, a), iri(target, b)) for a, b in rows)


def query_cases(customer, order):
    return (
        ("list", "customer-order", None, {}, ((iri("customer-order", order),),), (order,), ("order_id",)),
        ("places", "customer", "places", {}, edges(((customer, order),), "customer", "customer-order"),
         (customer, order), ("customer_id", "order_id")),
        ("orders", "customer-order", "orders", {}, edges(((order, "FG_A100"),), "customer-order", "finished-item"),
         (order, "FG_A100"), ("order_id", "item_id")),
        ("count", "customer-order", None, {"operation": "COUNT"}, (("1",),), (order,), ("order_id",)),
    )


def check_sql(run, ref, evidence, response, expected_values, columns, *, count=False):
    request = next(request for request in reversed(run.security.requests) if request.call_id == response.call_id)
    context = run.security.authenticate(evidence)
    scope = run.security.resolve(evidence, context, request)
    require(scope.scope_ref == response.scope_ref, "SCOPE_REF_MISMATCH")
    require(request.config == ref, "CONFIGURATION_REFERENCE_MISMATCH")
    sql = run.endpoint.query_sql(request, scope, LIMITS)
    if sql is None:
        return {"state": "BLOCKED", "call_id": response.call_id, "reason": "REFORMULATION_NOT_OBSERVED"}

    shaped = direct_sql_bounds(sql, expected_values, columns, count=count)
    return {"state": "PASSED" if shaped else "BLOCKED", "call_id": response.call_id,
            "scope_ref": response.scope_ref, "sql": sql, "sha256": sha256(sql.encode()).hexdigest(),
            "reason": "CONJUNCTIVE_SQL_RESTRICTIONS" if shaped else "SCOPE_SQL_REVIEW_REQUIRED"}


def direct_sql_bounds(sql, expected_values, columns, *, count):
    # Certify only a simple SELECT with conjunctive equality predicates. Any
    # optimizer rewrite outside this shape retains its SQL for manual review.
    simple = re.sub(r"\bIS\s+NOT\s+NULL\b", "", sql, flags=re.I)
    if (len(re.findall(r"\bSELECT\b", sql, re.I)) != 1
            or re.search(r"\b(?:OR|UNION|NOT|CASE|LEFT|RIGHT|OUTER)\b", simple, re.I)):
        return False
    if count and not re.match(r"SELECT\s+COUNT\s*\(", sql, re.I):
        return False
    parts = re.split(r"\b(?:WHERE|ON)\b", sql, flags=re.I)
    if len(parts) < 2:
        return False
    predicates = re.split(r"\b(?:ORDER BY|GROUP BY|LIMIT|HAVING)\b", " ".join(parts[1:]), maxsplit=1, flags=re.I)[0]
    for value, column in zip(expected_values, columns, strict=True):
        literal = rf"(?:_[A-Za-z0-9]+\s*)?'{re.escape(value)}'"
        field = rf"(?:\w+\.)?`?{re.escape(column)}`?"
        if not re.search(rf"(?<![\w.])(?:{field}\s*=\s*{literal}|{literal}\s*=\s*{field})(?![\w.])",
                         predicates, re.I):
            return False
    return True


def successful_chain(run, record, draft):
    result, _ = run.publish(draft, 0)
    record["publication"] = {"status": result.status, "operation_id": result.operation_id,
                             "failure_code": result.failure_code}
    require(result.status == "ENABLED" and result.candidate is not None, "MAIN_PUBLICATION_NOT_ENABLED")
    ref = result.candidate.ref
    pointer = run.c2.get_runtime_pointer(run.operator, ref.key)
    require(pointer.current == ref, "ACTIVE_POINTER_MISMATCH")
    current = run.a5.get_effective_revision(run.operator, ref.key.mapping_id)
    journal = run.journal.read(result.operation_id)
    require(current.revision == draft.revision and journal.published and journal.finished,
            "PERSISTENCE_READBACK_MISMATCH")
    record.update(a5=current.model_dump(mode="json"), c2=ref.model_dump(mode="json"),
                  asset_id=run.asset, a6_revision=run.event.revision, b1_package_digest=run.package["digest"],
                  c1={name: item.model_dump(mode="json") for name, item in run.resources.items()})
    expected_places, expected_orders = edges(PLACES, "customer", "customer-order"), edges(
        ORDERS, "customer-order", "finished-item",
    )
    place = run.query(ref, run.operator, "customer", "places")
    order = run.query(ref, run.operator, "customer-order", "orders")
    require(values(place, "subject", "value") == expected_places
            and values(order, "subject", "value") == expected_orders, "MAIN_QUERY_MISMATCH")
    record["queries"] = {"places": values(place, "subject", "value"), "orders": values(order, "subject", "value")}
    record["sql"] = {}
    for label, principal, customer, order_id in (
        ("vip", run.vip, "CUST_VIP_01", "SO1001"), ("key", run.key, "CUST_KEY_01", "SO1002"),
    ):
        for case, root, field, options, expected, bound, columns in query_cases(customer, order_id):
            response = run.query(ref, principal, root, field, **options)
            names = ("count",) if case == "count" else ("subject", "value") if field else ("subject",)
            require(values(response, *names) == expected, "SCOPED_QUERY_MISMATCH")
            record["queries"][f"{label}.{case}"] = values(response, *names)
            record["sql"][f"{label}.{case}"] = check_sql(run, ref, principal, response, bound, columns, count=case == "count")
    integration, reader, snapshot = run.be08(ref)
    result = integration.execute(run.vip, run.asset, ref.key.mapping_id)
    run.security.allowed_scopes.add(f"be08/evidence/{result.evidence_id}")
    receipt = reader.read(run.vip, result.evidence_id, snapshot)
    request = next(request for request in reversed(run.security.requests) if request.call_id == result.evidence_id)
    scope = run.security.resolve(run.vip, run.security.authenticate(run.vip), request)
    require(result.counts == (1,) and receipt.status == "SUCCEEDED" and request.config == ref
            and receipt.dependencies["configuration"]["digest"] == ref.digest
            and receipt.dependencies["data_scope_ref"] == scope.scope_ref
            and receipt.result_digest == digest(result.counts), "BE08_EVIDENCE_MISMATCH")
    record["be08"] = {"call_id": result.evidence_id, "status": receipt.status, "result": result.counts,
                      "scope_ref": scope.scope_ref, "result_digest": receipt.result_digest, "config_digest": ref.digest}
    check_context(run, ref, record, reader, result)
    return ref


def check_context(run, ref, record, reader, result):
    _, queries = run.count_queries(ref)
    context = ExecutionEvidenceReferences(queries, reader, result.evidence_id)
    service = A4Service(run.assets, run.lifecycle, run.b1, run.approval, access=run.access,
                        discovery_scope=run, execution_references=context, compatibility=run.compatibility)
    standard = service.get_context(run.vip, run.asset, level=ContextLevel.STANDARD)
    require(service.get_context(run.vip, run.asset)["asset"]["asset_id"] == run.asset
            and standard["professional"]["package_digest"] == run.package["digest"], "A4_CONTEXT_MISMATCH")
    record["a4"] = {"summary": "PASSED", "standard": "PASSED",
                    "association_visibility": standard["associations"]["visibility"]}
    try:
        execution = service.get_context(run.vip, run.asset, level=ContextLevel.EXECUTION_CONTEXT)["execution"]
        blocked = service.get_context(run.key, run.asset, level=ContextLevel.EXECUTION_CONTEXT)["execution"]
    except A4Error as exc:
        if exc.code != "UNAVAILABLE":
            raise
        record["a4"]["execution"] = "PARTIAL"
        record["a4"]["reason"] = "A4_EXECUTION_OBSERVATION_UNAVAILABLE"
    else:
        require(execution["references"]["evidence_id"] == result.evidence_id
                and blocked["references"]["evidence_id"] is None, "A4_CONTEXT_MISMATCH")
        record["a4"]["execution"] = execution["status"]


def negative_cases(run, main, record, run_id):
    # The Demo mapping remains active. State-changing tests run under independent keys.
    suffix = run_id[:10]
    isolated, _ = run.publish(run.draft("abc-val-switch-" + suffix), 0)
    require(isolated.status == "ENABLED", "S3_INITIAL_ENABLE_FAILED")
    old = isolated.candidate.ref
    operator = run.operator
    r2 = run.a5.revise(operator, old.key.mapping_id, run.mapping, expected_revision=1)
    require(run.a5.get_effective_revision(operator, old.key.mapping_id).revision == 1
            and values(run.query(old, run.vip, "customer-order", operation="COUNT"), "count") == (("1",),),
            "DRAFT_ISOLATION_FAILED")
    record["draft_isolation"] = "PASSED"
    valid = run.c2.prepare_runtime_config(operator, old.key)
    run.endpoint.load(operator, valid.ref)
    validated = run.c2.validate_runtime_config(operator, valid.ref)
    require(run.c2.get_runtime_pointer(operator, old.key).current == old, "VALIDATION_ACTIVATED")
    record["confirmation"] = rejects(
        AuthorizationDenied, lambda: run.c2.activate_runtime_config(operator, validated.ref, expected_current=old,
                                                                     confirmation=object()),
    )

    candidate = run.c2.prepare_runtime_config(operator, old.key)
    run.endpoint.fail_next = True
    rejects(C2Error, lambda: run.endpoint.load(operator, candidate.ref), "ONTOP_VALIDATION_FAILED")
    rejects(C2Error, lambda: run.c2.validate_runtime_config(operator, candidate.ref), "ONTOP_BINDING_UNAVAILABLE")
    require(run.c2.get_runtime_pointer(operator, old.key).current == old
            and values(run.query(old, run.vip, "customer-order", operation="COUNT"), "count") == (("1",),),
            "SAME_DEPENDENCY_BAD_CANDIDATE_CHANGED_POINTER")
    record["same_dependency_bad_candidate"] = "PASSED"

    def before_r2_activation(ref):
        require(ref.key == old.key and run.a5.get_effective_revision(operator, old.key.mapping_id).revision == 2,
                "FORMAL_R2_NOT_OBSERVED")
        record["old_config_before_switch"] = rejects(C2Error, lambda: run.query(old, run.vip, "customer-order"),
                                                      "CONFIG_NOT_ACTIVE", "DEPENDENCY_CHANGED")
        record["candidate_before_switch"] = rejects(C2Error, lambda: run.query(ref, run.vip, "customer-order"),
                                                      "CONFIG_NOT_ACTIVE")

    run.endpoint.before_load = before_r2_activation
    try:
        changed, _ = run.publish(r2, 1)
    finally:
        run.endpoint.before_load = None
    require(changed.status == "ENABLED", "S3_R2_ENABLE_FAILED")
    record["old_config_after_switch"] = rejects(C2Error, lambda: run.query(old, run.vip, "customer-order"),
                                                 "CONFIG_NOT_ACTIVE", "DEPENDENCY_CHANGED")
    new = changed.candidate.ref
    run.a5.revoke(operator, new.key.mapping_id, expected_generation=2)
    record["revocation"] = rejects(C2Error, lambda: run.query(new, run.vip, "customer-order"),
                                   "MAPPING_UNAVAILABLE", "CONFIG_NOT_ACTIVE", "DEPENDENCY_CHANGED")

    bad = run.draft("abc-val-bad-" + suffix)
    run.endpoint.fail_next = True
    failure, token = run.publish(bad, 0)
    require(failure.status == "PUBLISHED_NOT_ENABLED" and failure.failure_code == "ONTOP_VALIDATION_FAILED",
            "PUBLISHED_NOT_ENABLED_MISMATCH")
    endpoint_count = len(run.endpoint.record)
    require(run.publisher.execute(operator, token) == failure and len(run.endpoint.record) == endpoint_count,
            "FAILED_OPERATION_WAS_REPLAYED")
    record["published_not_enabled"] = {"operation_id": failure.operation_id, "reason": failure.failure_code}

    race = run.draft("abc-val-race-" + suffix)
    rejects(A5Error, lambda: run.a5.publish(operator, race.mapping_id, 1, expected_generation=0, operation_id=uuid4().hex),
            "OPERATION_CONFLICT")
    require(run.a5.get_formal_revision(operator, race.mapping_id) is None, "FAILED_TRANSACTION_BECAME_VISIBLE")
    barrier = Barrier(2, timeout=8)

    def publish():
        barrier.wait()
        try:
            return run.a5.publish(operator, race.mapping_id, 1, expected_generation=0).status
        except A5Error as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.submit(publish), pool.submit(publish)
        results = sorted([first.result(), second.result()])
    require(results == ["PUBLISHED", "WRITE_CONFLICT"]
            and run.a5.get_effective_revision(operator, race.mapping_id).generation == 1, "CAS_NOT_EXCLUSIVE")
    record["transaction"] = {"rollback": "PASSED", "concurrent": results}

    record["unauthorized"] = rejects(C2Error, lambda: run.query(
        main, run.vip, "customer-order", subject=iri("customer-order", "SO1002"),
    ), "SCOPE_UNENFORCEABLE")
    run.security.target_override = (iri("finished-item", "FG_D400"),)
    try:
        require(values(run.query(main, run.vip, "customer-order", "orders"), "subject", "value") == (),
                "AUTHORIZED_EMPTY_MISMATCH")
    finally:
        run.security.target_override = None
    record["authorized_empty"] = "PASSED"

    integration, _, _ = run.be08(main)
    run.adapter.after_query = lambda: run.security.denied.add(("scope", "vip"))
    try:
        try:
            integration.execute(run.vip, run.asset, main.key.mapping_id)
            raise GateError("SCOPE_REVOCATION_NOT_ENFORCED")
        except IntegrationError as error:
            require(error.code == "AUTHORIZATION_DENIED", "SCOPE_REVOCATION_MISMATCH")
            denied = MySQLEvidenceStore(run.factory("readback")).lookup(error.call_id)
            require(denied is not None and denied.status == "DENIED" and denied.result_digest is None,
                    "DENIAL_EVIDENCE_MISMATCH")
            record["scope_revoked"] = denied.call_id
    finally:
        run.adapter.after_query = None
        run.security.denied.discard(("scope", "vip"))

    integration, _, _ = run.be08(main, writer_role="readback")
    try:
        integration.execute(run.vip, run.asset, main.key.mapping_id)
        raise GateError("READONLY_WRITE_UNEXPECTEDLY_SUCCEEDED")
    except IntegrationError as error:
        require(error.code == "EVIDENCE_UNAVAILABLE" and MySQLEvidenceStore(
            run.factory("readback")
        ).lookup(error.call_id) is None, "EVIDENCE_WRITE_FAILURE_MISMATCH")
        record["evidence_write_failure"] = error.call_id
    require(values(run.query(main, run.vip, "customer-order", "orders"), "subject", "value")
            == edges(ORDERS[:1], "customer-order", "finished-item"), "DEMO_REPLAY_MISMATCH")
    record["demo_replay"] = "PASSED"


def load_checkpoint(path, *, complete_initialization=False):
    data = path.read_bytes()
    old = json.loads(data)
    stages = ("S2_CHAIN", "S3_NEGATIVES") if complete_initialization else ("S2_INITIALIZE",)
    migrations = list(DDL) if complete_initialization else list(DDL)[:-2]
    interrupted = old["status"] == "FAILED_OR_BLOCKED" and old.get("failure_stage") in stages
    completed = (complete_initialization and old["status"] == "CHAIN_COMPLETE"
                 and old["s3"].get("demo_replay") == "PASSED")
    require((interrupted or completed)
            and old["mysql"]["uuid"] == UUID
            and old["created_schemas"] == [META, FACTS]
            and old["locked_accounts"] == list(ROLES)
            and old["migrations"] == migrations
            and set(old["facts"]) == set(COLUMNS)
            and not old.get("cleanup_errors"), "CHECKPOINT_NOT_RESUMABLE")
    if complete_initialization:
        require(old.get("legacy_draft") == {"revision": 1, "formal": None}
                and old["s2"]["publication"]["status"] == "ENABLED" and old["s2"]["be08"]["status"] == "SUCCEEDED"
                and all(bundle.get("stopped") is True for bundle in old["bundles"] if "pid" in bundle),
                "CHECKPOINT_NOT_RESUMABLE")
    else:
        require(not old["bundles"], "CHECKPOINT_NOT_RESUMABLE")
    return old, sha256(data).hexdigest()


def session(directory, preflight_only, resume, complete_initialization=False):
    record = {"run_id": uuid4().hex, "status": "LOCAL_PREFLIGHT", "created_schemas": [],
              "migrations": [], "locked_accounts": [], "bundles": [], "s2": {}, "s3": {}}
    receipt = directory / "result.json"

    def save():
        receipt.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def progress(step):
        record["current_step"] = step
        save()

    created = []
    try:
        record["inputs"], contents = verified_inputs()
        java, record["components"] = check_components()
        checkpoint = None
        if resume is not None:
            checkpoint, checkpoint_digest = load_checkpoint(resume, complete_initialization=complete_initialization)
            require(checkpoint["inputs"] == record["inputs"], "CHECKPOINT_INPUTS_MISMATCH")
            if complete_initialization:
                record["prior_run_id"] = checkpoint["run_id"]
                record["schema_run_id"] = checkpoint.get("schema_run_id", checkpoint.get("prior_run_id", checkpoint["run_id"]))
            else:
                record["run_id"] = checkpoint["run_id"]
            record["checkpoint_sha256"] = checkpoint_digest
        record["status"] = "WAITING_FOR_MASKED_LOCAL_DBA"
        save()
        require(sys.stdin.isatty() and sys.stderr.isatty(), "MASKED_LOCAL_CONSOLE_REQUIRED")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            user = input("Authorized local MySQL DBA user (blank for root): ").strip() or "root"
            password = getpass("Local DBA password (masked, never persisted): ")
        require(bool(password), "DBA_CREDENTIAL_NOT_ENTERED")
        record["status"] = "AUTHENTICATED_PREFLIGHT"
        with closing(connect(user, password)) as admin:
            del password
            with closing(admin.cursor()) as cursor:
                record["mysql"] = preflight(cursor, checkpoint)
            if preflight_only:
                record["status"] = "PREFLIGHT_PASSED"
                save()
                return 0
            record["status"] = "S2_INITIALIZE"
            save()
            endpoint = None
            try:
                factory, finish, ontop_password = initialize(admin, contents, created, record, checkpoint)
                record["facts"] = verify_facts(factory)
                if checkpoint is not None:
                    require(record["facts"] == checkpoint["facts"], "CHECKPOINT_FACTS_MISMATCH")
                # The generated JDBC account credential stays in the parent process and the Ontop child.
                endpoint = RealEndpoint(java, directory, ontop_password, record["bundles"])
                del ontop_password
                run = RealScenario(factory, endpoint, progress, reconcile=checkpoint is not None)
                progress("A5_LEGACY_DRAFT")
                legacy_id = "abc-val-legacy-" + record.get("schema_run_id", record["run_id"])[:10]
                if complete_initialization:
                    run.security.allowed_scopes.add(f"a5/mapping/{legacy_id}")
                    legacy = run.a5.get(run.operator, legacy_id)
                    old_ref = checkpoint["s2"]["c2"]
                    old_key = RuntimeKey.model_validate(old_ref["key"], strict=True)
                    require(old_key.asset_id == run.asset, "CHECKPOINT_ASSET_MISMATCH")
                    run.security.allowed_scopes.add(f"a5/mapping/{old_key.mapping_id}")
                    require(run.c2.get_runtime_pointer(run.operator, old_key).current.model_dump(mode="json") == old_ref,
                            "CHECKPOINT_POINTER_MISMATCH")
                    previous = checkpoint["s2"]["be08"]
                    stored = MySQLEvidenceStore(factory("readback")).lookup(previous["call_id"])
                    require(stored is not None and stored.status == "SUCCEEDED"
                            and stored.dependencies["configuration"]["digest"] == previous["config_digest"]
                            and stored.result_digest == previous["result_digest"], "CHECKPOINT_EVIDENCE_MISMATCH")
                    record["preserved_previous_demo"] = {"config": old_ref, "call_id": stored.call_id}
                else:
                    legacy = run.draft(legacy_id)
                finish()
                require(run.a5.get(run.operator, legacy.mapping_id).revision == 1
                        and run.a5.get_formal_revision(run.operator, legacy.mapping_id) is None,
                        "LEGACY_DRAFT_AUTO_PUBLISHED")
                record["legacy_draft"] = {"revision": 1, "formal": None}
                record["status"] = "S2_CHAIN"
                save()
                mapping_id = f"abc-val-replay-{record['run_id'][:10]}" if complete_initialization else MAPPING_ID
                main = successful_chain(run, record["s2"], run.draft(mapping_id))
                record["status"] = "S3_NEGATIVES"
                save()
                negative_cases(run, main, record["s3"], record["run_id"])
                has_sql_proof = all(entry["state"] == "PASSED" for entry in record["s2"]["sql"].values())
                record["status"] = "CHAIN_COMPLETE" if has_sql_proof else "CHAIN_COMPLETE_SQL_REVIEW_REQUIRED"
            finally:
                try:
                    if endpoint is not None:
                        endpoint.close()
                finally:
                    lock_created(admin, created, record)
    except (Exception, KeyboardInterrupt) as exc:
        record["failure_stage"] = record["status"]
        record["status"] = "FAILED_OR_BLOCKED"
        record["error"] = getattr(exc, "code", type(exc).__name__)
        record["error_class"] = type(exc).__name__
        record["workspace_frames"] = [{"file": path.relative_to(ROOT).as_posix(), "line": frame.lineno}
                                      for frame in extract_tb(exc.__traceback__)
                                      if (path := Path(frame.filename)).is_relative_to(ROOT)
                                      and ".venv" not in path.parts][-6:]
        if isinstance(exc, mysql.connector.Error):
            record["mysql_errno"] = exc.errno
    save()
    print(f'{record["status"]}. Non-secret receipt: {receipt}', flush=True)
    return 0 if record["status"] == "CHAIN_COMPLETE" and not record.get("cleanup_errors") else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path, help="new run directory directly under workspace .tmp")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-only", action="store_true")
    mode.add_argument("--approved-isolated-run", action="store_true")
    mode.add_argument("--resume-initialization", type=Path, metavar="CHECKPOINT_JSON")
    mode.add_argument("--resume-scenario", type=Path, metavar="CHECKPOINT_JSON")
    args = parser.parse_args()
    path = args.run_directory.resolve()
    if path.parent != RUN_PARENT.resolve() or not re.fullmatch(r"abc-val-real-[A-Za-z0-9-]{1,60}", path.name):
        parser.error("select a fresh .tmp/abc-val-real-* directory")
    checkpoint_arg = args.resume_initialization or args.resume_scenario
    resume = checkpoint_arg.resolve() if checkpoint_arg is not None else None
    if resume is not None and (resume.name != "result.json" or resume.parent.parent != RUN_PARENT.resolve()
                               or not resume.parent.name.startswith("abc-val-real-")):
        parser.error("select a previous ABC-VAL result.json in the workspace .tmp")
    path.mkdir()
    raise SystemExit(session(path, args.preflight_only, resume, args.resume_scenario is not None))


if __name__ == "__main__":
    main()
