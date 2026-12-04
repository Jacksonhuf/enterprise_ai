from contextlib import closing

import pytest

from backend.tests.fixtures.a1_seed import REQUEST
from scripts.seeds import a1_seed_mysql as mysql
from scripts.seeds.a1_minimum_trusted import SeedError


TARGET = REQUEST.target


def grant_rows(role):
    account = f"`{role}_seed`@`localhost`"
    return [(f"GRANT USAGE ON *.* TO {account}",)] + [
        (f"GRANT {', '.join(sorted(actions))} ON `{TARGET.database}`.`{table}` TO {account}",)
        for table, actions in mysql._PRIVILEGES[role].items()
    ]


class Session:
    def __init__(self, role):
        self.identity = (TARGET.database, str(TARGET.instance_id), TARGET.port, f"{role}_seed@localhost", "NONE", 0, 0)
        self.grants = grant_rows(role)
        self.tables = [(table, "InnoDB") for table in mysql._TABLES]
        self.commands = []
        self.lock = 1
        self.closed = False

    def cursor(self):
        return Cursor(self)

    def close(self):
        self.closed = True


class Cursor:
    def __init__(self, session):
        self.session = session
        self.result = None

    def execute(self, sql, args=None):
        session = self.session
        session.commands.append((sql, args))
        if sql.startswith("SELECT DATABASE()"):
            self.result = session.identity
        elif sql == "SHOW GRANTS":
            self.result = session.grants
        elif sql.startswith("SELECT TABLE_NAME"):
            self.result = session.tables
        elif sql.startswith(("SELECT GET_LOCK", "SELECT IS_USED_LOCK")):
            self.result = (session.lock,)

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result

    def close(self):
        pass


@pytest.fixture
def connections(monkeypatch):
    sessions = {}

    def connect(*, host, port, database, user, **options):
        assert (host, port, database) == ("127.0.0.1", 3306, TARGET.database)
        assert options["autocommit"] is True
        role = user.removesuffix("_seed")
        session = sessions.setdefault(role, Session(role))
        return session

    monkeypatch.setattr(mysql.mysql.connector, "connect", connect)
    return sessions


def storage():
    return mysql.MySQLSeedStorage(TARGET, **{
        role: mysql.MySQLAccount(f"{role}_seed", "test-only") for role in ("reader", "b1", "assets", "lifecycle")
    })


def test_reader_sets_utc_readonly_and_writer_preflight_checks_three_roles(connections):
    store = storage()
    with closing(store.read_connection()) as reader:
        assert reader.commands[-2:] == [("SET SESSION time_zone = '+00:00'", None), ("SET SESSION TRANSACTION READ ONLY", None)]
    assert tuple(connections) == ("reader",)
    with store.exclusive() as held:
        store.writers(held)
        assert set(connections) == {"reader", "b1", "assets", "lifecycle"}
        assert all(connections[role].closed for role in ("b1", "assets", "lifecycle"))
        assert any("GET_LOCK" in sql for sql, _ in connections["reader"].commands)


@pytest.mark.parametrize(("field", "value", "code"), (
    (0, "ontology_demo_database", "DATABASE_TARGET_MISMATCH"),
    (1, "22222222-2222-4222-8222-222222222222", "DATABASE_TARGET_MISMATCH"),
    (2, 3307, "DATABASE_TARGET_MISMATCH"),
    (3, "reader_seed@%", "DATABASE_PRIVILEGES_INVALID"),
    (4, "`admin_role`@`%`", "DATABASE_PRIVILEGES_INVALID"),
))
def test_actual_server_and_identity_must_match(connections, field, value, code):
    session = connections["reader"] = Session("reader")
    identity = list(session.identity)
    identity[field] = value
    session.identity = tuple(identity)
    with pytest.raises(SeedError, match=code):
        storage().read_connection()
    assert session.closed


@pytest.mark.parametrize("excess", (
    "GRANT SELECT, INSERT ON *.* TO `reader_seed`@`localhost`",
    "GRANT SELECT ON `ontology_demo_database`.`inventory` TO `reader_seed`@`localhost`",
    "GRANT SELECT ON `abc_issue_fix_meta`.`a1_asset` TO `reader_seed`@`localhost` WITH GRANT OPTION",
    "GRANT `admin_role`@`%` TO `reader_seed`@`localhost`",
    "GRANT INSERT ON `abc_issue_fix_meta`.`a1_asset` TO `reader_seed`@`localhost`",
))
def test_extra_permissions_and_admin_fallback_are_rejected(connections, excess):
    session = connections["reader"] = Session("reader")
    session.grants.append((excess,))
    with pytest.raises(SeedError, match="DATABASE_PRIVILEGES_INVALID"):
        storage().read_connection()
    assert session.closed


def test_write_preflight_rejects_missing_role_even_after_other_accounts_pass(connections):
    session = connections["lifecycle"] = Session("lifecycle")
    session.grants.pop()
    store = storage()
    with store.exclusive() as held:
        with pytest.raises(SeedError, match="DATABASE_PRIVILEGES_INVALID"):
            store.writers(held)
    assert all(connection.closed for connection in connections.values())


def test_missing_schema_and_busy_lease_reject_before_write_connections(connections):
    session = connections["reader"] = Session("reader")
    session.tables.remove(("a1_asset", "InnoDB"))
    with pytest.raises(SeedError, match="DATABASE_SCHEMA_MISSING"), storage().exclusive():
        pytest.fail("incomplete schema entered write window")
    session.tables.append(("a1_asset", "InnoDB"))
    session.lock = 0
    with pytest.raises(SeedError, match="SEED_ALREADY_RUNNING"), storage().exclusive():
        pytest.fail("second connection entered write window")
    assert list(connections) == ["reader"]


def test_lost_lease_prevents_writer_connection(connections):
    store = storage()
    with store.exclusive() as held:
        connections["reader"].lock = 0
        with pytest.raises(SeedError, match="SEED_LOCK_LOST"):
            store.writers(held)
    assert list(connections) == ["reader"] and connections["reader"].closed
