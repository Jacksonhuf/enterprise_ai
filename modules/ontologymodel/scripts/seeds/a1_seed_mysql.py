"""Loopback-only MySQL storage for the OPT-02 seed. No SQL writes are issued here."""

from contextlib import closing, contextmanager
from dataclasses import dataclass, field
import re

import mysql.connector

from cognitive_platform.domains.a_assets import a123_mysql, a6_mysql
from cognitive_platform.domains.b_cognition import b1_mysql
from scripts.seeds.a1_minimum_trusted import EvidenceSource, Repositories, SeedError, SeedTarget


_B1_TABLES = ("b1_model", "b1_version", "b1_member", "b1_entity", "b1_review", "b1_reference")
_ASSET_TABLES = ("a1_asset", "a2_asset_metadata", "a3_asset_responsibility", "a3_asset_responsibility_history")
_LIFECYCLE_TABLES = ("a6_asset_lifecycle_event",)
_TABLES = frozenset(_B1_TABLES + _ASSET_TABLES + _LIFECYCLE_TABLES)
_PRIVILEGES = {
    "reader": {table: {"SELECT"} for table in _TABLES},
    "b1": {table: {"SELECT", "INSERT"} for table in _B1_TABLES},
    "assets": {table: {"SELECT", "INSERT"} for table in _ASSET_TABLES},
    "lifecycle": {table: {"SELECT", "INSERT"} for table in _LIFECYCLE_TABLES},
}
# InnoDB SELECT FOR UPDATE requires a qualifying privilege on the locked tables.
_PRIVILEGES["b1"]["b1_model"].add("UPDATE (label)")
_PRIVILEGES["b1"]["b1_version"].add("UPDATE (graph_metadata)")
_GRANT = re.compile(r"GRANT (.+) ON (\*\.\*|`[a-z0-9_]+`\.`[a-z0-9_]+`) TO `[^`]+`@`[^`]+`")
_LOCK = "abc_issue_fix_meta:opt-02:a1-minimum"


@dataclass(frozen=True, repr=False)
class MySQLAccount:
    user: str
    password: str = field(repr=False)

    def __post_init__(self):
        if (not isinstance(self.user, str) or not re.fullmatch(r"[a-zA-Z0-9_]{1,32}", self.user)
                or not isinstance(self.password, str) or not self.password):
            raise SeedError("DATABASE_ACCOUNT_MISSING")


def _check_grants(rows, database, role):
    permissions = {}
    for (line,) in rows:
        match = _GRANT.fullmatch(line)
        if match is None:
            raise SeedError("DATABASE_PRIVILEGES_INVALID")
        actions, target = match.groups()
        if (actions, target) == ("USAGE", "*.*"):
            continue
        prefix = f"`{database}`.`"
        if not target.startswith(prefix):
            raise SeedError("DATABASE_PRIVILEGES_INVALID")
        table = target[len(prefix):-1]
        permissions.setdefault(table, set()).update(action.strip().replace("`", "") for action in actions.split(","))
    if permissions != _PRIVILEGES[role]:
        raise SeedError("DATABASE_PRIVILEGES_INVALID")


class MySQLSeedStorage:
    evidence_source = EvidenceSource.MYSQL_TEST

    def __init__(self, target: SeedTarget, *, reader: MySQLAccount, b1: MySQLAccount | None = None,
                 assets: MySQLAccount | None = None, lifecycle: MySQLAccount | None = None):
        if type(target) is not SeedTarget or type(reader) is not MySQLAccount:
            raise SeedError("TARGET_NOT_ISOLATED")
        self.target = target
        self._accounts = {"reader": reader, "b1": b1, "assets": assets, "lifecycle": lifecycle}
        accounts = [account for account in self._accounts.values() if account is not None]
        if (not all(type(account) is MySQLAccount for account in accounts)
                or len({account.user.casefold() for account in accounts}) != len(accounts)):
            raise SeedError("DATABASE_ACCOUNTS_NOT_SEPARATE")

    def _connect(self, role):
        account = self._accounts[role]
        if account is None:
            raise SeedError("DATABASE_ACCOUNT_MISSING")
        target = self.target
        try:
            connection = mysql.connector.connect(
                host=target.host, port=target.port, database=target.database, user=account.user,
                password=account.password, connection_timeout=5, read_timeout=5, write_timeout=5,
                autocommit=True,
            )
        except mysql.connector.Error:
            raise SeedError("DATABASE_UNAVAILABLE") from None
        try:
            with closing(connection.cursor()) as cursor:
                cursor.execute("SELECT DATABASE(), @@server_uuid, @@port, CURRENT_USER(), CURRENT_ROLE(), @@read_only, @@super_read_only")
                database, instance, port, user, active_role, readonly, super_readonly = cursor.fetchone()
                if (database, instance, port) != (target.database, str(target.instance_id), target.port):
                    raise SeedError("DATABASE_TARGET_MISMATCH")
                if (user not in {f"{account.user}@localhost", f"{account.user}@127.0.0.1"}
                        or active_role != "NONE"):
                    raise SeedError("DATABASE_PRIVILEGES_INVALID")
                if role != "reader" and (readonly or super_readonly):
                    raise SeedError("DATABASE_WRITE_UNAVAILABLE")
                cursor.execute("SHOW GRANTS")
                _check_grants(cursor.fetchall(), target.database, role)
                cursor.execute("SET SESSION time_zone = '+00:00'")
                if role == "reader":
                    cursor.execute("SET SESSION TRANSACTION READ ONLY")
            return connection
        except (SeedError, mysql.connector.Error) as error:
            connection.close()
            if isinstance(error, SeedError):
                raise
            raise SeedError("DATABASE_UNAVAILABLE") from None

    def readers(self):
        connect = self.read_connection
        return Repositories(b1_mysql.MySQLRepository(connect), a123_mysql.MySQLRepository(connect),
                            a6_mysql.MySQLRepository(connect))

    def read_connection(self):
        """Return a verified read-only session for the seed and its readback."""
        return self._connect("reader")

    def writers(self, assert_exclusive):
        def connect(role):
            assert_exclusive()
            return self._connect(role)

        for role in ("b1", "assets", "lifecycle"):
            with closing(connect(role)):
                pass
        return Repositories(b1_mysql.MySQLRepository(lambda: connect("b1")),
                            a123_mysql.MySQLRepository(lambda: connect("assets")),
                            a6_mysql.MySQLRepository(lambda: connect("lifecycle")))

    @contextmanager
    def exclusive(self):
        with closing(self.read_connection()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT TABLE_NAME, ENGINE FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA=DATABASE()")
            tables = dict(cursor.fetchall())
            if any(tables.get(table) != "InnoDB" for table in _TABLES):
                raise SeedError("DATABASE_SCHEMA_MISSING")
            cursor.execute("SELECT GET_LOCK(%s, 0)", (_LOCK,))
            if cursor.fetchone() != (1,):
                raise SeedError("SEED_ALREADY_RUNNING")

            def assert_exclusive():
                try:
                    cursor.execute("SELECT IS_USED_LOCK(%s) = CONNECTION_ID()", (_LOCK,))
                    held = cursor.fetchone() == (1,)
                except mysql.connector.Error:
                    held = False
                if not held:
                    raise SeedError("SEED_LOCK_LOST")

            # Closing the dedicated session releases the advisory lock on every exit.
            yield assert_exclusive
