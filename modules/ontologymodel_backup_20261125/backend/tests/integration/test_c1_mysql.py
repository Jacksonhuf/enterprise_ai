"""Requires G-DB approval for real writes to the dedicated BE-04 test schema."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
from uuid import uuid4

import mysql.connector
import pytest

from cognitive_platform.domains.c_resources.c1_model import (
    C1Error, ColumnComment, DataResource, DataSource, Derivative, Document, Graph, Origin, Relational,
)
from cognitive_platform.domains.c_resources.c1_mysql import MySQLRepository
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


pytestmark = pytest.mark.skipif(
    os.getenv("C1_MYSQL_L2") != "1", reason="Requires G-DB approval for isolated BE-04 writes",
)
SCHEMA = "ecp_c1_be04_test"
EVIDENCE = object()
USER = Principal(PrincipalKind.USER, "be04-test-user")
CLIENT = Principal(PrincipalKind.APPLICATION, "be04-test-client")


class Identity:
    def authenticate(self, evidence):
        if evidence is EVIDENCE:
            return SecurityContext(CallMode.DELEGATED, USER, CLIENT, "isolated-c1-mysql-test")


class Policy:
    def __init__(self, scopes, client_scopes):
        self._grants = {USER: frozenset(scopes), CLIENT: frozenset(client_scopes)}

    def grant(self, principal, request):
        return Grant(principal, request.action, request.resource, self._grants[principal])


@pytest.fixture
def repository():
    try:
        port = int(os.environ["C1_MYSQL_PORT"])
        user = os.environ["C1_MYSQL_USER"]
        password = os.environ["C1_MYSQL_PASSWORD"]
        if (os.getenv("C1_MYSQL_SCHEMA") != SCHEMA or os.getenv("C1_MYSQL_HOST") != "127.0.0.1"
                or not 1 <= port <= 65535 or not user or not password):
            raise ValueError()
    except (KeyError, ValueError):
        pytest.fail("BE-04 requires explicit local test schema, account and credentials", pytrace=False)

    def connect():
        return mysql.connector.connect(
            host="127.0.0.1", port=port, user=user, password=password, database=SCHEMA, charset="utf8mb4",
            connection_timeout=5, read_timeout=15, write_timeout=15, raise_on_warnings=True,
        )

    return MySQLRepository(connect)


def test_mysql_metadata_survives_reconnect_with_authorized_results_and_link_updates(repository):
    run = uuid4().hex[:12]
    mysql, neo4j, docs = (
        DataSource(f"{run}-mysql", "MYSQL", "Business data", "db.test", 3306, "BE04_DATA_RO"),
        DataSource(f"{run}-neo4j", "NEO4J", "Graph", "graph.test", 7687),
        DataSource(f"{run}-docs", "DOCUMENT", "Docs"),
    )
    held = DataResource(f"{run}-held", mysql.source_id, "Dataset", Relational(
        "business", "inventory", "TABLE", "HELD", table_comment="库存",
        column_comments=(ColumnComment("inventory_id", "记录编号"),),
        comments_observed_at="2026-11-20T17:00:00+08:00",
    ))
    referenced = replace(held, resource_id=f"{run}-external", location=Relational(
        "external", "inventory_summary", "VIEW", "REFERENCED",
    ))
    graph = DataResource(f"{run}-graph", neo4j.source_id, "Instance graph", Graph("demo", load_batch_id="run1"),
                         (Origin(held.resource_id, "run1"),))
    doc = DataResource(f"{run}-doc", docs.source_id, "Instruction", Document("docs/one", "How to work", "ext-1"))
    derived = tuple(DataResource(f"{run}-{kind.lower()}", docs.source_id, "Part",
                                 Derivative(kind, doc.resource_id, f"docs/{kind.lower()}"))
                    for kind in ("CHUNK", "VECTOR", "INDEX"))
    sources, resources = (mysql, neo4j, docs), (held, referenced, graph, doc, *derived)
    scopes = [*(f"c1/source/{item.source_id}" for item in sources),
              *(f"c1/resource/{item.resource_id}" for item in resources)]
    app = C1Service(repository, identity_provider=Identity(), policy_provider=Policy(scopes, scopes))
    for source in sources:
        assert app.register_source(EVIDENCE, source) == 1
    for resource in resources:
        assert app.register_resource(EVIDENCE, resource) == 1
    with pytest.raises(C1Error, match="ALREADY_EXISTS"):
        app.register_source(EVIDENCE, mysql)
    updated = replace(mysql, title="Business data revised")
    assert app.update_source(EVIDENCE, updated, expected_revision=1) == 2
    assert app.get_source(EVIDENCE, mysql.source_id)["credential_ref"] == "BE04_DATA_RO"
    selected = app.list_resources(EVIDENCE, (held.resource_id, referenced.resource_id),
                                  source_ids=(mysql.source_id,), query="dataset", mode="HELD")
    assert [row["resource_id"] for row in selected] == [held.resource_id]
    assert selected[0]["location"]["column_comments"] == [{"column": "inventory_id", "comment": "记录编号"}]
    assert app.get_resource(EVIDENCE, referenced.resource_id)["supply_mode"] == "REFERENCED"
    initial = app.get_resource(EVIDENCE, graph.resource_id, related_ids=(held.resource_id,))
    assert initial["origins"] == [{"resource_id": held.resource_id, "batch_id": "run1"}]
    revised = replace(graph, origins=(Origin(referenced.resource_id, "run2"),))
    assert app.update_resource(EVIDENCE, revised, expected_revision=1) == 2
    with pytest.raises(C1Error, match="WRITE_CONFLICT"):
        app.update_resource(EVIDENCE, graph, expected_revision=1)
    saved = app.get_resource(EVIDENCE, graph.resource_id, related_ids=(held.resource_id, referenced.resource_id))
    assert saved["origins"] == [{"resource_id": referenced.resource_id, "batch_id": "run2"}]

    def update_same_revision(title):
        try:
            return app.update_resource(EVIDENCE, replace(revised, title=title), expected_revision=2)
        except C1Error as failure:
            return failure.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = pool.map(update_same_revision, ("Graph update A", "Graph update B"), timeout=30)
        assert set(outcomes) == {3, "WRITE_CONFLICT"}
    assert app.get_resource(EVIDENCE, doc.resource_id)["location"]["external_id"] == "ext-1"
    children = app.list_resources(EVIDENCE, tuple(item.resource_id for item in derived), document_id=doc.resource_id)
    assert {item["kind"] for item in children} == {"CHUNK", "VECTOR", "INDEX"}
    assert all(item["document_id"] == doc.resource_id for item in children)
    assert not app.list_resources(EVIDENCE, tuple(item.resource_id for item in derived))
    restricted = C1Service(repository, identity_provider=Identity(), policy_provider=Policy(
        scopes, [f"c1/resource/{graph.resource_id}"],
    ))
    assert restricted.get_resource(EVIDENCE, graph.resource_id)["origins"] == []
    with pytest.raises(AuthorizationDenied):
        restricted.list_resources(EVIDENCE, (graph.resource_id, held.resource_id), query="graph")
