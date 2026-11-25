import pytest
from mysql.connector import DatabaseError

from cognitive_platform.domains.b_cognition.b1_model import B1Error, Model, Version
from cognitive_platform.domains.b_cognition.b1_mysql import MySQLRepository
from cognitive_platform.domains.b_cognition.b1_service import B1Service
from cognitive_platform.domains.g_governance.access_control import Grant
from cognitive_platform.shared.errors import AuthorizationDenied
from cognitive_platform.shared.security_context import CallMode, Principal, PrincipalKind, SecurityContext


MODEL = Model("orders", "order-model")
FIRST = Version(MODEL, "1")
SECOND = Version(Model("supply", "supply-model"), "3")
USER = Principal(PrincipalKind.USER, "contract-user")
AGENT = Principal(PrincipalKind.AGENT, "contract-agent")
DIRECT = SecurityContext(CallMode.DIRECT, USER, source="isolated-contract")
DELEGATED = SecurityContext(CallMode.DELEGATED, USER, AGENT, "isolated-contract")
EVIDENCE = object()


class Identity:
    def __init__(self, context=DIRECT):
        self.context = context

    def authenticate(self, evidence):
        return self.context if evidence is EVIDENCE else None


class Policy:
    def __init__(self, scopes, agent_scopes=()):
        self.scopes = frozenset(scopes)
        self.agent_scopes = frozenset(agent_scopes)
        self.requests = []

    def grant(self, principal, request):
        self.requests.append((principal, request))
        granted = self.scopes if principal == USER else self.agent_scopes
        return Grant(principal, request.action, request.resource, granted) if granted else None


class FaultyPolicy:
    def grant(self, principal, request):
        raise TimeoutError("not safe to expose")


def no_database():
    pytest.fail("G1 denial must precede opening the repository")


@pytest.mark.parametrize("method,args,kwargs", [
    ("register", (MODEL, "Orders"), {}),
    ("catalog", ([MODEL],), {}),
    ("import_package", (FIRST, []), {}),
    ("read_package", (FIRST,), {}),
    ("rebuild_index", (FIRST,), {}),
    ("browse", (FIRST,), {}),
    ("annotate", (FIRST, "urn:test:order", "Order", [], ""), {}),
    ("annotation_history", (FIRST, "urn:test:order"), {}),
    ("search", ((FIRST,),), {"text": "order"}),
    ("outgoing", (FIRST,), {"targets": (SECOND,)}),
    ("incoming", (SECOND, "urn:test:supplier"), {"sources": (FIRST,)}),
    ("record_review", (FIRST, "APPROVED"), {}),
])
def test_u09_all_public_use_cases_default_deny_self_reported_identity(method, args, kwargs):
    service = B1Service(MySQLRepository(no_database))
    with pytest.raises(AuthorizationDenied):
        getattr(service, method)(DIRECT, *args, **kwargs)


@pytest.mark.parametrize("identity,policy,evidence,keys", [
    (None, Policy([FIRST.scope()]), EVIDENCE, (FIRST,)),
    (Identity(), None, EVIDENCE, (FIRST,)),
    (Identity(), Policy([FIRST.scope()]), DIRECT, (FIRST,)),
    (Identity(), FaultyPolicy(), EVIDENCE, (FIRST,)),
    (Identity(), Policy([FIRST.scope()]), EVIDENCE, ()),
    (Identity(), Policy([FIRST.scope()]), EVIDENCE, ("*",)),
    (Identity(), Policy([MODEL.scope()]), EVIDENCE, (FIRST,)),
    (Identity(), Policy([FIRST.scope()]), EVIDENCE, (FIRST, SECOND)),
    (Identity(DELEGATED), Policy([FIRST.scope()], [SECOND.scope()]), EVIDENCE, (FIRST,)),
    (Identity(DELEGATED), Policy([FIRST.scope()]), EVIDENCE, (FIRST,)),
])
def test_u09_bad_identity_policy_and_scope_never_touch_storage(identity, policy, evidence, keys):
    service = B1Service(MySQLRepository(no_database), identity_provider=identity, policy_provider=policy)
    with pytest.raises(AuthorizationDenied) as denied:
        service.search(evidence, keys, text="order")
    assert denied.value.__context__ is None


class RecordingConnection:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def start_transaction(self, **settings):
        self.calls.append(("start", settings))

    def cursor(self, **settings):
        return self

    def execute(self, statement, params):
        self.statement = statement
        self.params = params
        self.calls.append(("sql", (" ".join(statement.split()), params)))
        if self.fail:
            raise DatabaseError("connector detail must stay private")

    def fetchone(self):
        if "SELECT v.id" in self.statement:
            return {"id": 13 if self.params[0] == b"orders" else 29, "digest": "unused", "validation": "[]"}
        return None

    def fetchall(self):
        return []

    def commit(self):
        self.calls.append(("commit", None))

    def rollback(self):
        self.calls.append(("rollback", None))

    def close(self):
        self.calls.append(("close", None))


def test_u07_u08_u09_delegated_g1_and_mysql_query_parameters_scope_both_ends():
    connection = RecordingConnection()
    policy = Policy([FIRST.scope(), SECOND.scope()], [FIRST.scope(), SECOND.scope()])
    service = B1Service(MySQLRepository(lambda: connection), identity_provider=Identity(DELEGATED), policy_provider=policy)
    assert service.search(EVIDENCE, [FIRST], text="' ORDER_％") == []
    assert service.outgoing(EVIDENCE, FIRST, targets=(SECOND,)) == []
    assert service.incoming(EVIDENCE, SECOND, "urn:test:supplier", sources=(FIRST,)) == []
    statements = [entry for kind, entry in connection.calls if kind == "sql"]
    assert [params for sql, params in statements if "SELECT v.id" in sql] == [
        (b"orders", b"order-model", b"1"), (b"supply", b"supply-model", b"3"), (b"orders", b"order-model", b"1"),
        (b"orders", b"order-model", b"1"), (b"supply", b"supply-model", b"3")]
    assert all("m.domain_key = %s AND m.model_key = %s AND v.version_key = %s" in sql
               for sql, _ in statements if "SELECT v.id" in sql)
    search, outgoing, incoming = [entry for entry in statements if "SELECT v.id" not in entry[0]]
    assert "e.version_id IN (%s)" in search[0] and search[1][0] == 13 and "ORDER_" not in search[0]
    assert "bound_id IN (%s)" in outgoing[0] and "WHERE source_version_id = %s" in outgoing[0]
    assert outgoing[1] == (29, 29, "[29]", 13)
    assert "WHERE bound_id = %s AND target_iri = %s AND source_version_id IN (%s)" in incoming[0]
    assert incoming[1] == (29, b"urn:test:supplier", 13)
    assert [principal for principal, _ in policy.requests] == [USER, AGENT] * 3
    assert all(request.action == "b1.read" and request.resource == "b1.version" for _, request in policy.requests)
    assert sum(kind == "commit" for kind, _ in connection.calls) == 3


def test_u05_u10_storage_error_rolls_back_closes_and_does_not_expose_connector_detail():
    connection = RecordingConnection(fail=True)
    service = B1Service(MySQLRepository(lambda: connection), identity_provider=Identity(), policy_provider=Policy([MODEL.scope()]))
    with pytest.raises(B1Error, match="^STORAGE_ERROR$") as failure:
        service.register(EVIDENCE, MODEL, "Order")
    assert [kind for kind, _ in connection.calls] == ["start", "sql", "rollback", "close", "close"]
    assert failure.value.__context__ is None
