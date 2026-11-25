from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
from uuid import uuid4

import pytest

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Member, Model, Version
from cognitive_platform.domains.b_cognition.b1_mysql import MySQLRepository, _Store
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


pytestmark = pytest.mark.skipif(os.environ.get("B1_MYSQL_L2") != "1", reason="Requires explicitly approved BE-03 isolated MySQL L2")
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "b1"
SAMPLE = FIXTURES.parents[2] / "resources" / "ontology" / "B1_supply_chain_ontology_v1.1.ttl"
SUPPLIER = "urn:be03:supply:Supplier"
ORDER = "urn:be03:orders:Order"
EVIDENCE = object()
SCHEMA = "ecp_b1_be03_test"


def members(*names):
    return [Member(name, (FIXTURES / name).read_bytes()) for name in names]


class Identity:
    def authenticate(self, evidence):
        if evidence is EVIDENCE:
            return SecurityContext(CallMode.DIRECT, Principal(PrincipalKind.USER, "isolated-db-test"), source="isolated-l2")


class Policy:
    def __init__(self, scopes):
        self.scopes = frozenset(key.scope() for key in scopes)

    def grant(self, principal, request):
        return Grant(principal, request.action, request.resource, self.scopes) if self.scopes else None


@pytest.fixture(scope="module")
def repository():
    if (os.environ.get("B1_MYSQL_L2") != "1" or os.environ.get("B1_MYSQL_HOST") != "127.0.0.1"
            or os.environ.get("B1_MYSQL_SCHEMA") != SCHEMA):
        pytest.fail("BE-03 requires explicit test opt-in on the loopback isolated schema", pytrace=False)
    try:
        port = int(os.environ["B1_MYSQL_PORT"])
        user = os.environ["B1_MYSQL_USER"]
        password = os.environ["B1_MYSQL_PASSWORD"]
        if not 1 <= port <= 65535 or not user or not password:
            raise ValueError
    except (KeyError, ValueError):
        pytest.fail("Isolated MySQL credentials/port are not configured", pytrace=False)
    import mysql.connector

    def connect():
        return mysql.connector.connect(host="127.0.0.1", port=port, database=SCHEMA, user=user, password=password,
                                       charset="utf8mb4", connection_timeout=5, read_timeout=15, write_timeout=15,
                                       raise_on_warnings=True)

    return MySQLRepository(connect)


@pytest.fixture
def keys():
    prefix = uuid4().hex[:12]
    orders = Model(prefix + "-orders", prefix + "-order-model")
    supply = Model(prefix + "-supply", prefix + "-supply-model")
    return orders, supply, *(Version(orders, str(number)) for number in (1, 2, 3, 4)), Version(supply, "1"), Version(supply, "2")


def service(repository, keys):
    return B1Service(repository, identity_provider=Identity(), policy_provider=Policy(keys))


def test_mysql_u01_through_u09_reads_back_versions_and_scopes(repository, keys):
    orders, supply, source_v1, source_v2, source_v3, malformed, target_v1, target_v2 = keys
    duplicate_model = Model(orders.domain, supply.model + "-duplicate")
    duplicate_domain = Model(supply.domain + "-duplicate", orders.model)
    app = service(repository, (*keys, duplicate_model, duplicate_domain))
    app.register(EVIDENCE, orders, "Orders")
    app.register(EVIDENCE, supply, "Supply")
    assert app.catalog(EVIDENCE, (orders, supply)) == [{"key": orders, "label": "Orders"}, {"key": supply, "label": "Supply"}]
    for key in (duplicate_model, duplicate_domain):
        with pytest.raises(B1Error, match="MODEL_CONFLICT"):
            app.register(EVIDENCE, key, "Conflict")
    raw = SAMPLE.read_bytes()
    supply_members = [*members("target.ttl"), Member("supply-chain.ttl", raw)]
    first = app.import_package(EVIDENCE, target_v1, supply_members)
    assert [item["status"] for item in first["validation"]] == ["PASSED"] * 3 + ["NOT_APPLICABLE"]
    assert app.read_package(EVIDENCE, target_v1)["members"] == [
        (member.name, member.content, sha256(member.content).hexdigest()) for member in supply_members[::-1]]
    assert {"OPEN_EXTERNAL_ENTITY", "SQL_ONLY_PROPOSED_OPEN", "OPEN_STRUCTURE"} <= {
        row[2] for row in app.browse(EVIDENCE, target_v1)["professional_open"] if row[0] == "MODELING_OPEN"}
    for invalid in ([Member("../outside.ttl", b"x")], members("invalid.ttl")):
        with pytest.raises(B1Error, match="VALIDATION_FAILED"):
            app.import_package(EVIDENCE, malformed, invalid)
        with pytest.raises(B1Error, match="NOT_FOUND"):
            app.read_package(EVIDENCE, malformed)
    app.annotate(EVIDENCE, target_v1, SUPPLIER, "Supplier One", ["Old vendor"], "First")
    app.annotate(EVIDENCE, target_v1, SUPPLIER, "Supplier Two", ["Trading partner"], "Second")
    app.record_review(EVIDENCE, target_v1, "APPROVED")
    assert app.import_package(EVIDENCE, target_v1, supply_members[::-1]) == {**first, "created": False}
    with pytest.raises(B1Error, match="VERSION_CONFLICT"):
        app.import_package(EVIDENCE, target_v1, members("target.ttl"))
    package = app.read_package(EVIDENCE, target_v1)
    assert package["technical_status"] == "CANDIDATE" and package["reviews"][0]["outcome"] == "APPROVED"
    assert [row["revision"] for row in app.annotation_history(EVIDENCE, target_v1, SUPPLIER)] == [1, 2]
    supplier = next(row for row in app.browse(EVIDENCE, target_v1)["entities"] if row["iri"] == SUPPLIER)
    assert supplier["annotation"]["aliases"] == ["Trading partner"]
    assert supplier["labels"][0][0] == "供应商" and supplier["overlay_differences"] == ["name", "description"]
    app.import_package(EVIDENCE, source_v1, members("source.ttl"))
    property_iri = "urn:be03:orders:code"
    app.annotate(EVIDENCE, source_v1, property_iri, "Order code", ["Code"], "Identifier")
    assert app.annotation_history(EVIDENCE, source_v1, property_iri)[0]["description"] == "Identifier"
    part = members("source.ttl", "relations.ttl")
    app.import_package(EVIDENCE, source_v2, part, targets=(target_v1,))
    assert any(row["iri"] == ORDER and row["restrictions"] for row in app.browse(EVIDENCE, source_v2)["entities"])
    assert not app.annotation_history(EVIDENCE, source_v2, property_iri)
    app.import_package(EVIDENCE, target_v2, members("target.ttl"))
    assert app.annotation_history(EVIDENCE, target_v2, SUPPLIER) == []
    assert [row["key"] for row in app.search(EVIDENCE, (source_v2, target_v1, target_v2), text="Trading PARTNER")] == [target_v1]
    assert {row["key"] for row in app.search(EVIDENCE, (source_v2, target_v1, target_v2), iri=SUPPLIER)} == {target_v1, target_v2}
    assert not app.import_package(EVIDENCE, source_v2, part[::-1], targets=(target_v2,))["created"]
    assert {(row["target"], row["status"]) for row in app.outgoing(EVIDENCE, source_v2, targets=(target_v1, target_v2))} == {
        (target_v1, "RESOLVED"), (None, "UNRESOLVED")}
    assert [row["source"] for row in app.incoming(EVIDENCE, target_v1, SUPPLIER, sources=(source_v1, source_v2))] == [source_v2]
    assert app.incoming(EVIDENCE, target_v2, SUPPLIER, sources=(source_v2,)) == []
    app.import_package(EVIDENCE, source_v3, part, targets=(target_v1, target_v2))
    assert {row["status"] for row in app.outgoing(EVIDENCE, source_v3, targets=(target_v1, target_v2))} == {"AMBIGUOUS", "UNRESOLVED"}
    limited = service(repository, (source_v2, target_v2))
    with pytest.raises(AuthorizationDenied):
        limited.search(EVIDENCE, (target_v1, target_v2), iri=SUPPLIER)
    assert [row["key"] for row in limited.search(EVIDENCE, (target_v2,), iri=SUPPLIER)] == [target_v2]
    assert {row["status"] for row in limited.outgoing(EVIDENCE, source_v2, targets=(target_v2,))} == {"UNRESOLVED"}
    with pytest.raises(AuthorizationDenied):
        limited.incoming(EVIDENCE, target_v1, SUPPLIER, sources=(source_v2,))
    app.rebuild_index(EVIDENCE, source_v2)
    app.rebuild_index(EVIDENCE, target_v1)
    assert app.read_package(EVIDENCE, target_v1) == package
    assert app.annotation_history(EVIDENCE, target_v1, SUPPLIER)[-1]["revision"] == 2
    assert [row["source"] for row in app.incoming(EVIDENCE, target_v1, SUPPLIER, sources=(source_v2,))] == [source_v2]


def test_mysql_u05_u10_failed_insert_rolls_back_and_concurrent_retry_is_idempotent(repository, keys, monkeypatch):
    orders, supply, source_v1, source_v2, _, _, target_v1, _ = keys
    app = service(repository, keys)
    app.register(EVIDENCE, orders, "Orders")
    app.register(EVIDENCE, supply, "Supply")
    app.import_package(EVIDENCE, source_v1, members("source.ttl"))
    app.import_package(EVIDENCE, target_v1, members("target.ttl"))
    old = app.read_package(EVIDENCE, source_v1)
    insert_reference = _Store.insert_reference

    def duplicate_reference(store, *args):
        insert_reference(store, *args)
        insert_reference(store, *args)

    parts = members("source.ttl", "relations.ttl")
    with monkeypatch.context() as patch:
        patch.setattr(_Store, "insert_reference", duplicate_reference)
        with pytest.raises(B1Error, match="STORAGE_ERROR"):
            app.import_package(EVIDENCE, source_v2, parts, targets=(target_v1,))
    with pytest.raises(B1Error, match="NOT_FOUND"):
        app.read_package(EVIDENCE, source_v2)
    assert app.incoming(EVIDENCE, target_v1, SUPPLIER, sources=(source_v2,)) == []
    assert app.read_package(EVIDENCE, source_v1) == old
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(app.import_package, EVIDENCE, source_v2, parts, targets=(target_v1,)) for _ in range(2)]
        assert {job.result(timeout=45)["created"] for job in jobs} == {True, False}
    assert app.read_package(EVIDENCE, source_v2)["members"] == [(part.name, part.content, part.digest) for part in parts[::-1]]
