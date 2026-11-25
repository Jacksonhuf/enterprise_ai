"""Inspection and comparison shared by the fixed seven-table tools."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from uuid import uuid4

import mysql.connector
from dotenv import load_dotenv

SOURCE = "ontology_demo_database"
TARGET = "cognitive_platform_data"
KEYS = {
    "inventory": "inventory_id",
    "inventory_inbound": "inbound_id",
    "purchase_orders": "po_id",
    "work_center_calendar": "calendar_id",
    "work_center_shifts": "shift_id",
    "work_center_maintenance_schedule": "maintenance_id",
    "atp_commitments": "commitment_id",
}
BATCH_SIZE = 250
LOCK = "be04.cognitive_platform_data"
_IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,63}")


class PlanError(Exception):
    def __init__(self, code, table=None):
        self.code = code
        self.table = table
        super().__init__(code)


@dataclass(frozen=True)
class Table:
    name: str
    key: str
    columns: tuple[str, ...]
    source_ddl: str
    target_ddl: str
    temporal_columns: frozenset[str]


@dataclass(frozen=True)
class Snapshot:
    count: int
    keys_sha256: str
    data_sha256: str


def load_plan():
    path = Path(__file__).with_name("mysql_mapping.json")
    document = json.loads(path.read_text(encoding="utf-8"))
    if ((document["version"], document["source_database"], document["target_database"])
            != ("be04-mysql-v1", SOURCE, TARGET) or document["tables"].keys() != KEYS.keys()):
        raise PlanError("UNAPPROVED_MAPPING")
    tables = []
    for name, key in KEYS.items():
        specification = document["tables"][name]
        columns = tuple(specification["columns"])
        temporal = frozenset(specification["temporal_columns"])
        hashes = (specification["source_create_sha256"], specification["target_create_sha256"])
        if (specification["key"] != key or key not in columns or len(set(columns)) != len(columns)
                or not all(_IDENTIFIER.fullmatch(column) for column in columns)
                or not temporal <= set(columns) or key in temporal
                or not all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in hashes)):
            raise PlanError("UNAPPROVED_MAPPING", name)
        tables.append(Table(name, key, columns, *hashes, temporal))
    return tuple(tables)


def target_reader_configured():
    return bool(os.getenv("BE04_MYSQL_TARGET_READ_USER") or os.getenv("BE04_MYSQL_TARGET_READ_PASSWORD"))


@contextmanager
def connect(role):
    host = os.getenv("BE04_MYSQL_HOST", "127.0.0.1")
    try:
        port = int(os.getenv("BE04_MYSQL_PORT", "3306"))
    except ValueError:
        raise PlanError("INVALID_MYSQL_ENDPOINT") from None
    if host not in ("127.0.0.1", "localhost", "::1") or not 1 <= port <= 65535:
        raise PlanError("INVALID_MYSQL_ENDPOINT")
    database = SOURCE if role in ("SOURCE", "GRAPH_SOURCE") else TARGET
    user = os.getenv(f"BE04_MYSQL_{role}_USER")
    password = os.getenv(f"BE04_MYSQL_{role}_PASSWORD")
    if not user or not password:
        raise PlanError(f"{role}_CREDENTIALS_REQUIRED")
    with mysql.connector.connect(
        host=host, port=port, user=user, password=password, database=database, charset="utf8mb4",
        autocommit=False, connection_timeout=5, read_timeout=30, write_timeout=30, raise_on_warnings=True,
    ) as connection:
        yield connection


def _one(connection, statement, parameters=()):
    with connection.cursor(buffered=True) as cursor:
        cursor.execute(statement, parameters)
        return cursor.fetchone()


def connection_facts(connection, database):
    selected, account, version, instance = _one(connection, "SELECT DATABASE(), CURRENT_USER(), VERSION(), @@server_uuid")
    if selected != database:
        raise PlanError("UNEXPECTED_SCHEMA")
    return account, version, instance


def lock_target(connection):
    if _one(connection, "SELECT GET_LOCK(%s, 0)", (LOCK,)) != (1,):
        raise PlanError("TARGET_IN_USE")


def confirm_schema(connection, database, tables):
    if database == TARGET:
        with connection.cursor(buffered=True) as cursor:
            cursor.execute(
                "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s",
                (TARGET,),
            )
            actual = {row[0] for row in cursor.fetchall()}
        if actual != KEYS.keys():
            raise PlanError("TARGET_TABLE_SET_DIFFERS")
    for table in tables:
        _, ddl = _one(connection, f"SHOW CREATE TABLE {qualified(database, table.name)}")
        expected = table.source_ddl if database == SOURCE else table.target_ddl
        if sha256(ddl.encode("utf-8")).hexdigest() != expected:
            raise PlanError("SCHEMA_DIFFERS", table.name)


def quoted(identifier):
    return f"`{identifier}`"


def qualified(database, table):
    return f"{quoted(database)}.{quoted(table)}"


def _sql_columns(table):
    return ", ".join(quoted(column) for column in table.columns)


def rows(connection, database, table, *, lock=False):
    # The connector conflates invalid/zero temporal values with SQL NULL in its type conversion.
    # Read canonical SQL text for temporal columns so conversion never silently changes a value.
    columns = ", ".join(
        f"CAST({quoted(column)} AS CHAR)" if column in table.temporal_columns else quoted(column)
        for column in table.columns
    )
    statement = (f"SELECT {columns} FROM {qualified(database, table.name)} "
                 f"ORDER BY CAST({quoted(table.key)} AS BINARY)")
    if lock:
        statement += " FOR SHARE"
    with connection.cursor() as cursor:
        cursor.execute(statement)
        while batch := cursor.fetchmany(BATCH_SIZE):
            yield batch


def _typed_value(value):
    if isinstance(value, Decimal):
        return {"decimal": format(value, "f")}
    raise PlanError("UNSUPPORTED_ROW_VALUE")


def _update(digest, value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=_typed_value,
                         allow_nan=False).encode("utf-8")
    digest.update(len(encoded).to_bytes(8, "big"))
    digest.update(encoded)


def fingerprint(table, batches):
    keys, data = sha256(), sha256()
    index = table.columns.index(table.key)
    count = 0
    previous = None
    for batch in batches:
        for row in batch:
            key = row[index]
            if not isinstance(key, str) or not key or key != key.strip() or key == previous:
                raise PlanError("INVALID_BUSINESS_KEY", table.name)
            _update(keys, key)
            _update(data, row)
            previous = key
            count += 1
    return Snapshot(count, keys.hexdigest(), data.hexdigest())


def snapshot(connection, database, tables, *, lock=False):
    result = {}
    for table in tables:
        if database == SOURCE:
            count, distinct = _one(
                connection, f"SELECT COUNT(*), COUNT(DISTINCT {quoted(table.key)}) FROM {qualified(SOURCE, table.name)}",
            )
            if count != distinct:
                raise PlanError("INVALID_BUSINESS_KEY", table.name)
        result[table.name] = fingerprint(table, rows(connection, database, table, lock=lock))
    return result


def compare(source, target):
    if target is None:
        return "target_not_checked"
    if source == target:
        return "identical"
    if all(record.count == 0 for record in target.values()):
        return "empty"
    return "conflict"


def transfer(source, target, tables):
    for table in tables:
        statement = (f"INSERT INTO {qualified(TARGET, table.name)} ({_sql_columns(table)}) "
                     f"VALUES ({', '.join('%s' for _ in table.columns)})")
        with target.cursor() as cursor:
            for batch in rows(source, SOURCE, table):
                cursor.executemany(statement, batch)


def report(operation):
    return {
        "run_id": str(uuid4()), "time_utc": datetime.now(timezone.utc).isoformat(),
        "operation": operation, "mapping": "be04-mysql-v1", "source_database": SOURCE, "target_database": TARGET,
    }


def add_statistics(report, tables, source, target=None):
    report["tables"] = [{
        "table": table.name, "key": table.key, "column_count": len(table.columns),
        "source": asdict(source[table.name]),
        "target": asdict(target[table.name]) if target is not None else None,
        "matches": source[table.name] == target[table.name] if target is not None else None,
    } for table in tables]


def inspect_source(connection, tables):
    connection.start_transaction(isolation_level="REPEATABLE READ", consistent_snapshot=True, readonly=True)
    account, version, instance = connection_facts(connection, SOURCE)
    confirm_schema(connection, SOURCE, tables)
    return account, version, instance, snapshot(connection, SOURCE, tables)


def emit_report(args, operation, run):
    evidence = report(operation)
    try:
        if args.env_file is not None:
            if not args.env_file.is_file():
                raise PlanError("ENV_FILE_UNAVAILABLE")
            load_dotenv(args.env_file, override=False)
        status = run(evidence)
    except PlanError as failure:
        evidence["status"] = "failed"
        evidence["error"] = {"code": failure.code, "table": failure.table}
        status = 2
    except mysql.connector.Error as failure:
        evidence["status"] = "failed"
        evidence["error"] = {"code": "MYSQL_ERROR", "errno": failure.errno}
        status = 2
    except (OSError, ValueError, KeyError, TypeError):
        evidence["status"] = "failed"
        evidence["error"] = {"code": "INVALID_LOCAL_CONFIGURATION_OR_DATA"}
        status = 2
    print(json.dumps(evidence, ensure_ascii=True, indent=2))
    return status
