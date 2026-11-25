from contextlib import contextmanager
from dataclasses import replace

from mysql.connector import Error
import pytest

from cognitive_platform.domains.c_resources.c1_model import C1Error, DataResource, DataSource, Derivative, Document, Origin
from cognitive_platform.domains.c_resources.c1_mysql import MySQLRepository
from cognitive_platform.domains.c_resources.c1_service import C1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext

USER = Principal(PrincipalKind.USER, "user")
CLIENT = Principal(PrincipalKind.APPLICATION, "application")
CONTEXT = SecurityContext(CallMode.DELEGATED, USER, CLIENT, "controlled-test")
EVIDENCE = object()


class Identity:
    def authenticate(self, evidence):
        return CONTEXT if evidence is EVIDENCE else None


class Policy:
    def __init__(self, user, client):
        self.scopes = {USER: frozenset(user), CLIENT: frozenset(client)}

    def grant(self, principal, request):
        scope = self.scopes[principal]
        if scope:
            return Grant(principal, request.action, "c1.metadata", scope)


class RecordingConnection:
    def __init__(self, results=(), error=None):
        self.results = iter(results)
        self.error = error
        self.statements = []
        self.actions = []
        self.rowcount = 1

    def start_transaction(self, **options):
        self.actions.append(options)

    def cursor(self, **options):
        return self

    def execute(self, statement, parameters):
        self.statements.append((statement, parameters))
        if self.error:
            raise self.error

    def fetchall(self):
        return next(self.results)

    def executemany(self, statement, parameters):
        self.execute(statement, parameters)

    def commit(self):
        self.actions.append("commit")

    def rollback(self):
        self.actions.append("rollback")

    def close(self):
        self.actions.append("close")


def configured(connection, *ids):
    return C1Service(MySQLRepository(lambda: connection), identity_provider=Identity(), policy_provider=Policy(ids, ids))


def forbidden_connection():
    pytest.fail("Unauthorized call reached the repository")


@pytest.mark.parametrize("method, args", [
    ("list_resources", (("doc",),)), ("get_resource", ("doc",)),
    ("list_sources", (("src",),)), ("get_source", ("src",)),
    ("register_source", (DataSource("src", "DOCUMENT", "Docs"),)),
    ("register_resource", (DataResource("doc", "src", "Doc", Document("docs/doc")),)),
])
def test_default_deny_and_self_asserted_context_do_not_connect(method, args):
    app = C1Service(MySQLRepository(forbidden_connection))
    with pytest.raises(AuthorizationDenied):
        getattr(app, method)(CONTEXT, *args)


def test_delegated_scope_is_intersection_and_rejects_wildcard_filters():
    app = C1Service(
        MySQLRepository(forbidden_connection), identity_provider=Identity(),
        policy_provider=Policy(("c1/resource/doc", "c1/resource/private"), ("c1/resource/doc",)),
    )
    with pytest.raises(AuthorizationDenied):
        app.list_resources(EVIDENCE, ("doc", "private"), query="*")
    with pytest.raises(AuthorizationDenied):
        app.get_resource(EVIDENCE, "doc", related_ids=("private",))
    with pytest.raises(AuthorizationDenied):
        app.list_resources(EVIDENCE, ("*",))
    with pytest.raises(AuthorizationDenied):
        app.get_resource(CONTEXT, "doc")


def test_mysql_queries_are_restricted_before_read_and_nested_refs_are_filtered():
    row = {"resource_id": "chunk", "source_id": "private-source", "kind": "CHUNK", "title": "Work",
           "supply_mode": None, "document_id": "private-parent", "location": '{"storage_key":"parts/1"}', "revision": 1}
    db = RecordingConnection(([row], [{"resource_id": "chunk", "origin_resource_id": "input", "batch_id": "run-1"}]))
    app = configured(db, "c1/resource/chunk", "c1/resource/input")
    result = app.list_resources(EVIDENCE, ("chunk",), related_ids=("input",), kind="CHUNK", query="Work")
    assert result[0]["source_id"] is None and result[0]["document_id"] is None
    assert result[0]["origins"] == [{"resource_id": "input", "batch_id": "run-1"}]
    assert "WHERE resource_id IN (%s)" in db.statements[0][0]
    assert db.statements[0][1] == ("chunk", "CHUNK", "Work", "Work")
    assert "origin_resource_id IN (%s, %s)" in db.statements[1][0]
    assert db.statements[1][1] == ("chunk", "chunk", "input")
    assert db.actions[0]["readonly"] is True


def test_wrong_kind_parent_rejects_before_mutation():
    db = RecordingConnection(([{"resource_id": "parent", "kind": "GRAPH"}], [{"kind": "DOCUMENT"}]))
    app = configured(db, "c1/resource/child", "c1/resource/parent", "c1/source/src")
    child = DataResource("child", "src", "Child", Derivative("CHUNK", "parent", "chunks/1"))
    with pytest.raises(C1Error, match="INVALID_ASSOCIATION"):
        app.register_resource(EVIDENCE, child)
    assert all(statement.startswith("SELECT") for statement, _ in db.statements)
    assert "rollback" in db.actions


def test_update_replaces_links_in_same_transaction_with_revision_guard():
    db = RecordingConnection((
        [{"resource_id": "doc", "kind": "DOCUMENT"}, {"resource_id": "origin", "kind": "GRAPH"}],
        [{"kind": "DOCUMENT"}],
    ))
    app = configured(db, "c1/resource/doc", "c1/resource/origin", "c1/source/src")
    doc = DataResource("doc", "src", "Document", Document("docs/one"), (Origin("origin", "run-1"),))
    assert app.update_resource(EVIDENCE, doc, expected_revision=7) == 8
    assert "AND revision = %s" in db.statements[2][0]
    assert db.statements[2][1][-2:] == ("doc", 7)
    assert db.statements[3][1] == ("doc",)
    assert db.statements[4][1] == [("doc", "origin", "run-1")]
    assert "commit" in db.actions


def test_database_errors_are_redacted():
    db = RecordingConnection(error=Error("password=SYNTHETIC", errno=1062))
    app = configured(db, "c1/source/src")
    with pytest.raises(C1Error, match="ALREADY_EXISTS") as failure:
        app.register_source(EVIDENCE, DataSource("src", "DOCUMENT", "Docs"))
    assert failure.value.__context__ is None
    assert "rollback" in db.actions and "commit" not in db.actions


def test_connection_factory_failures_are_redacted():
    def broken_factory():
        raise ValueError("password=SYNTHETIC")

    ids = ("c1/source/src",)
    app = C1Service(MySQLRepository(broken_factory), identity_provider=Identity(), policy_provider=Policy(ids, ids))
    with pytest.raises(C1Error, match="STORAGE_ERROR") as failure:
        app.list_sources(EVIDENCE, ("src",))
    assert failure.value.__context__ is None
