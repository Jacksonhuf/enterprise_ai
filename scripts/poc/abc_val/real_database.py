"""Database provisioning and readback for the approved ABC-VAL schemas only."""

from contextlib import closing
from hashlib import sha256
import re

import mysql.connector

from scripts.poc.abc_val.scenario import COLUMNS, ROOT, SEED_DIGEST, TTL_DIGEST


HOST, PORT = "127.0.0.1", 3306
UUID = "f81673cb-c2d0-11f1-a7b7-2ceafc278d1d"
META, FACTS = "ecp_abcval_meta", "ecp_abcval_facts"
HOST_ACCOUNT = "'@'127.0.0.1'"
TABLES = {
    "b1": ("b1_model", "b1_version", "b1_member", "b1_entity", "b1_annotation", "b1_review", "b1_reference"),
    "a123": ("a1_asset", "a2_asset_metadata", "a3_asset_responsibility", "a3_asset_responsibility_history"),
    "a6": ("a6_asset_lifecycle_event",),
    "c1": ("c1_source", "c1_resource", "c1_resource_origin"),
    "a5": ("a5_mapping", "a5_mapping_revision", "a5_mapping_formal", "a5_publish_operation"),
    "c2": ("c2_runtime_slot", "c2_runtime_config"),
    "be08": ("be08_runtime_evidence",),
}
ROLES = ("migrate", "seed", *TABLES, "readback", "ontop")
DDL = {
    "b1/001_create_b1_semantic_assets.sql": "776fbbeee7c26dafdda888d677ffceb68d5b8b94865236b23b405a7c57cfaf74",
    "a1_a2_a3/001_create_a123_assets.sql": "217f995fa4bbc17751a0a7bda5c618f0cfdca6bc8f08da8d1608b53e95da4d86",
    "a6/001_create_a6_lifecycle.sql": "ab29f995164ba99023d83e1dd457c396d2ba6545dc467d248199d08d5edc37f8",
    "c1/001_create_c1_metadata.sql": "3aad28b469a3f8083f0faffa3453234c19e433b4c2489e1ec97ee04e14afefcc",
    "a5/001_create_a5_mapping.sql": "206bf2fb9902a9864ee6e250de5d3b883b4349955725c724819ecd6ff42615c2",
    "c2/001_create_c2_runtime.sql": "eb50657ecd998571e9ece1a0f946a600b2fbd2f0ff4cd0df7ce3bb2d8aada057",
    "be08/001_create_be08_runtime_evidence.sql": "7dc84799ff1962dcc19051d6f55c59e880a2ca5b0bfd4d3b91046e8597577ecb",
    "a5/002_add_a5_release.sql": "9188756a89b7875286ab821b2209d9bb25ac55167a5043d5184ca2bcee6e48e7",
    "a5/003_add_a5_publish_operation.sql": "615285382014c312247c58e6ff23f56ecba6e8ab7fa970743967e382be9fae36",
}


class GateError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def require(condition, code):
    if not condition:
        raise GateError(code)


def connect(user, password, database=None):
    return mysql.connector.connect(
        host=HOST, port=PORT, user=user, password=password, database=database,
        connection_timeout=5, read_timeout=12, write_timeout=12, allow_local_infile=False,
    )


def rows(cursor, sql, values=()):
    cursor.execute(sql, values)
    return cursor.fetchall() if cursor.with_rows else ()


def account(role):
    require(role in ROLES, "UNKNOWN_ROLE")
    return "abcval_" + role


def grantee(role):
    return "'" + account(role) + HOST_ACCOUNT


def verified_inputs():
    hashes = {f"scripts/migrations/{name}": checksum for name, checksum in DDL.items()}
    hashes.update({
        "scripts/poc/abc_val/fixture.sql": "721117f75bf6bf1949876ab398798ece4fe9972bf753ddd4d04e3b954c68aec8",
        "scripts/data_setup/mysql/create-database.sql": SEED_DIGEST,
        "backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl": TTL_DIGEST,
    })
    contents = {}
    for name, expected in hashes.items():
        raw = (ROOT / name).read_bytes()
        require(sha256(raw).hexdigest() == expected, "INPUT_DIGEST_MISMATCH")
        contents[name] = raw.decode("utf-8")
    return hashes, contents


def preflight(cursor, checkpoint=None):
    uuid, version, port, identity, _, partial_revokes = rows(
        cursor, "SELECT @@server_uuid, @@version, @@port, CURRENT_USER(), CURRENT_ROLE(), @@GLOBAL.partial_revokes",
    )[0]
    require((uuid, version, port) == (UUID, "8.4.11", PORT), "MYSQL_TARGET_MISMATCH")
    require(bool(rows(cursor, "SHOW GRANTS")), "ADMIN_GRANTS_UNVERIFIED")
    schemas = rows(cursor, "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA "
                           "WHERE SCHEMA_NAME IN (%s, %s)", (META, FACTS))
    names = tuple(account(role) for role in ROLES)
    slots = ", ".join(["%s"] * len(names))
    accounts = rows(cursor, f"SELECT User, Host, account_locked FROM mysql.user WHERE User IN ({slots})", names)
    if checkpoint is None:
        require(not schemas, "SCHEMA_CONFLICT")
        require(not accounts, "ACCOUNT_CONFLICT")
    else:
        require(set(schemas) == {(META,), (FACTS,)}
                and set(accounts) == {(name, HOST, "Y") for name in names}, "CHECKPOINT_IDENTITY_MISMATCH")
        actual = rows(cursor, "SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM information_schema.TABLES "
                              "WHERE TABLE_SCHEMA IN (%s, %s)", (META, FACTS))
        full = checkpoint["migrations"] == list(DDL)
        expected = {(META, table, "BASE TABLE") for role, tables in TABLES.items()
                    for table in (tables[:2] if role == "a5" and not full else tables)}
        expected |= {(FACTS, table, "BASE TABLE") for table in COLUMNS}
        require(set(actual) == expected, "CHECKPOINT_TABLES_MISMATCH")
    return {"uuid": uuid, "version": version, "port": port, "admin_account": identity,
            "partial_revokes": bool(partial_revokes),
            "schema_conflicts": 0, "account_conflicts": 0}


def planned_grants(partial_revokes=False):
    grants = {role: {} for role in ROLES}
    for schema in (META, FACTS):
        literal = schema if partial_revokes else schema.replace("_", r"\_")
        grants["migrate"][f"{chr(96)}{literal}{chr(96)}.*"] = ("CREATE", "REFERENCES")
    for role, tables in TABLES.items():
        for table in tables:
            target = f"{META}.{table}"
            grants["readback"][target] = ("SELECT",)
            grants[role][target] = ("INSERT",) if role == "be08" else ("SELECT", "INSERT")
    for role, table in (("b1", "b1_annotation"), ("c1", "c1_resource_origin")):
        grants[role][f"{META}.{table}"] = ("SELECT",)
    for role, table, columns in (
        ("b1", "b1_model", "label"), ("b1", "b1_version", "graph_metadata"),
        ("a5", "a5_mapping", "current_revision"),
        ("a5", "a5_mapping_formal", "revision, generation, status"),
        ("a5", "a5_publish_operation", "published, finished, failure_code"),
        ("c2", "c2_runtime_slot", "asset_id, current_revision, last_revision"),
        ("c2", "c2_runtime_config", "runtime_status"),
    ):
        grants[role][f"{META}.{table}"] += (f"UPDATE ({columns})",)
    for table in COLUMNS:
        target = f"{FACTS}.{table}"
        for role, privilege in (("seed", "INSERT"), ("readback", "SELECT"), ("ontop", "SELECT")):
            grants[role][target] = (privilege,)
    return grants


def grant(cursor, grants, *, pending=()):
    for role, objects in grants.items():
        for target, privileges in objects.items():
            if target not in pending:
                rows(cursor, f"GRANT {', '.join(privileges)} ON {target} TO {grantee(role)}")


def normalize_grant(text):
    # MySQL can reorder per-column privileges and table privileges in SHOW GRANTS.
    statement = text.replace(chr(96), "").replace("'", "").lower()
    match = re.fullmatch(r"grant (.+) on ([\w.*\\]+) to ([\w.@]+)", statement)
    require(match is not None, "UNEXPECTED_EFFECTIVE_GRANT")
    actions, target, identity = match.groups()
    return target, identity, frozenset(
        (name, frozenset(col.strip() for col in columns.split(",") if col.strip()))
        for name, columns in re.findall(r"(?:^|,\s*)([a-z ]+?)(?:\s*\(([^)]+)\))?(?=,|$)", actions)
    )


def verify_grants(factory, grants, record):
    approved = {}
    for role, objects in grants.items():
        with closing(factory(role, None)()) as db, closing(db.cursor()) as cursor:
            identity, active_role = rows(cursor, "SELECT CURRENT_USER(), CURRENT_ROLE()")[0]
            require(identity == f"{account(role)}@{HOST}" and active_role == "NONE", "TEST_IDENTITY_MISMATCH")
            actual = {normalize_grant(line) for line, in rows(cursor, "SHOW GRANTS")}
            require(actual == expected_grants(role, objects), "EFFECTIVE_GRANT_MISMATCH")
            approved[role] = objects
    record["verified_grants"] = approved


def expected_grants(role, objects):
    expected = {normalize_grant(f"GRANT {', '.join(verbs)} ON {target} TO {grantee(role)}")
                for target, verbs in objects.items()}
    return expected | {normalize_grant(f"GRANT USAGE ON *.* TO {grantee(role)}")}


def run_sql(db, script, *, statement_prefixes):
    with closing(db.cursor()) as cursor:
        for statement in script.split(";"):
            statement = "\n".join(line for line in statement.splitlines() if not line.lstrip().startswith("--"))
            if statement.strip():
                require(statement.strip().upper().startswith(statement_prefixes), "UNEXPECTED_SQL_STATEMENT")
                rows(cursor, statement)
    db.commit()


def initialize(admin, contents, created, record, checkpoint=None):
    passwords = {}
    grants = planned_grants(record["mysql"]["partial_revokes"])
    late = {f"{META}.{table}" for table in TABLES["a5"][2:]}
    full = checkpoint is not None and checkpoint["migrations"] == list(DDL)
    early = grants if full else {
        role: {target: verbs for target, verbs in objects.items() if target not in late}
        for role, objects in grants.items()
    }
    with closing(admin.cursor()) as cursor:
        if checkpoint is None:
            for schema in (META, FACTS):
                rows(cursor, f"CREATE DATABASE {schema} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
                record["created_schemas"].append(schema)
            commands = "CREATE USER {user} IDENTIFIED BY RANDOM PASSWORD"
        else:
            history = f"{META}.a3_asset_responsibility_history"
            for role, objects in early.items():
                actual = {normalize_grant(line) for line, in rows(cursor, f"SHOW GRANTS FOR {grantee(role)}")}
                previous = objects | {history: ("SELECT",)} if role == "a123" else objects
                require(actual in (expected_grants(role, objects), expected_grants(role, previous)),
                        "CHECKPOINT_GRANTS_MISMATCH")
            record["created_schemas"] = checkpoint["created_schemas"]
            record["migrations"] = checkpoint["migrations"]
            commands = "ALTER USER {user} IDENTIFIED BY RANDOM PASSWORD ACCOUNT UNLOCK"
        for role in ROLES:
            result = rows(cursor, commands.format(user=grantee(role)))[0]
            created.append(role)
            require(result[:2] == (account(role), HOST) and bool(result[2]), "TEST_CREDENTIAL_FAILED")
            passwords[role] = result[2]
        if checkpoint is None:
            grant(cursor, {"migrate": grants["migrate"]})
        else:
            rows(cursor, f"GRANT INSERT ON {history} TO {grantee('a123')}")

    def factory(role, schema=META):
        require(schema in (META, FACTS, None), "DATABASE_NOT_APPROVED")
        return lambda: connect(account(role), passwords[role], schema)

    def migrate(name):
        with closing(factory("migrate")()) as db:
            run_sql(db, contents[f"scripts/migrations/{name}"], statement_prefixes=("CREATE TABLE ",))
        record["migrations"].append(name)

    if checkpoint is None:
        verify_grants(factory, {role: (grants[role] if role == "migrate" else {}) for role in grants}, record)
        for name in list(DDL)[:-2]:
            migrate(name)
        create, seed = contents["scripts/poc/abc_val/fixture.sql"].split("INSERT INTO ", 1)
        with closing(factory("migrate", FACTS)()) as db:
            run_sql(db, create, statement_prefixes=("CREATE TABLE ",))
        with closing(admin.cursor()) as cursor:
            grant(cursor, {role: objects for role, objects in early.items() if role != "migrate"})
        verify_grants(factory, early, record)
        with closing(factory("seed", FACTS)()) as db:
            run_sql(db, "INSERT INTO " + seed, statement_prefixes=("INSERT INTO ",))
    else:
        verify_grants(factory, early, record)

    def finish_a5():
        if full:
            return
        for name in list(DDL)[-2:]:
            migrate(name)
        with closing(admin.cursor()) as cursor:
            selected = {role: {target: verbs for target, verbs in objects.items() if target in late}
                        for role, objects in grants.items()}
            grant(cursor, selected)
        verify_grants(factory, grants, record)

    return factory, finish_a5, passwords["ontop"]


def lock_created(admin, created, record):
    with closing(admin.cursor()) as cursor:
        for role in created:
            try:
                rows(cursor, f"ALTER USER {grantee(role)} ACCOUNT LOCK")
                locked = rows(cursor, "SELECT account_locked FROM mysql.user WHERE User = %s AND Host = %s",
                              (account(role), HOST))
                require(locked == [("Y",)], "ACCOUNT_LOCK_UNVERIFIED")
                record["locked_accounts"].append(role)
            except (mysql.connector.Error, GateError):
                record.setdefault("cleanup_errors", []).append(role)
