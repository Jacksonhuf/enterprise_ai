"""Create fresh BE-11 schemas on the known development MySQL instance."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
from secrets import token_hex, token_urlsafe
import json
import os
import re
import subprocess
import sys

import mysql.connector

from cognitive_platform.config import get_mysql_config

from scripts.poc.abc_val.real_database import HOST, PORT, UUID
from scripts.poc.abc_val.scenario import ROOT, SEED, SEED_DIGEST
from scripts.poc.be11.ontop_probe import probe


HERE = Path(__file__).resolve().parent
MIGRATIONS = (
    "b1/001_create_b1_semantic_assets.sql",
    "a1_a2_a3/001_create_a123_assets.sql",
    "a6/001_create_a6_lifecycle.sql",
    "a1_a2_a3/002_allow_b2_binding.sql",
    "b2/001_create_b2_definitions.sql",
    "a5/004_create_a5_ordinary_association.sql",
)
B1_TABLES = ("b1_model", "b1_version", "b1_member", "b1_entity", "b1_annotation", "b1_review", "b1_reference")
FACT_TABLES = ("customers", "customer_orders", "atp_commitments")
GRANTS = {
    "b1": {table: "SELECT, INSERT" + (", UPDATE" if table in ("b1_model", "b1_version") else "")
           for table in B1_TABLES},
    "b2": {"b2_object": "SELECT, INSERT, UPDATE", "b2_version": "SELECT, INSERT", "b2_term_guard": "SELECT, UPDATE"},
    "a123": {"a1_asset": "SELECT, INSERT, UPDATE", "a2_asset_metadata": "SELECT, INSERT, UPDATE",
             "a3_asset_responsibility": "SELECT, INSERT, UPDATE", "a3_asset_responsibility_history": "SELECT, INSERT"},
    "a5": {"a5_ordinary_association": "SELECT, INSERT, UPDATE"},
    "a6": {"a6_asset_lifecycle_event": "SELECT, INSERT"},
    "facts": dict.fromkeys(FACT_TABLES, "SELECT"),
}


def execute(cursor, sql, args=()):
    cursor.execute(sql, args)
    return cursor.fetchall() if cursor.with_rows else ()


def statements(text):
    return (part.strip() for part in re.sub(r"^\s*--[^\n]*", "", text, flags=re.MULTILINE).split(";") if part.strip())


def prepare(cursor, meta, facts):
    digests = {}
    for schema in (meta, facts):
        execute(cursor, f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
    execute(cursor, f"USE `{meta}`")
    for path in MIGRATIONS:
        raw = (ROOT / "scripts/migrations" / path).read_bytes()
        for sql in statements(raw.decode("utf-8")):
            execute(cursor, sql)
        digests[path] = sha256(raw).hexdigest()
    execute(cursor, f"USE `{facts}`")
    raw = SEED.read_bytes()
    if sha256(raw).hexdigest() != SEED_DIGEST:
        raise RuntimeError("REUSED_SEED_DIGEST_MISMATCH")
    for table in FACT_TABLES:
        for prefix in ("CREATE TABLE ", "INSERT INTO "):
            matches = [sql for sql in statements(raw.decode("utf-8"))
                       if re.match(rf"^{prefix}{table}\s*\(", sql)]
            if len(matches) != 1:
                raise RuntimeError("REUSED_SQL_NOT_UNIQUE")
            execute(cursor, matches[0])
    for sql in statements((HERE / "fixture.sql").read_text(encoding="utf-8")):
        execute(cursor, sql)
    counts = {table: execute(cursor, f"SELECT COUNT(*) FROM `{table}`")[0][0] for table in FACT_TABLES}
    print(json.dumps({"migrations": digests, "facts_count": counts}, sort_keys=True), flush=True)


def main():
    cfg = get_mysql_config()
    if cfg["host"] not in (HOST, "localhost", "::1") or cfg["port"] != PORT or not cfg["user"] or not cfg["password"]:
        raise RuntimeError("LOCAL_AUTH_CONFIG_UNAVAILABLE")
    cfg.update(host=HOST, database=None, connection_timeout=5, autocommit=True, allow_local_infile=False)
    run = token_hex(4)
    meta, facts = f"ecp_be11_{run}_meta", f"ecp_be11_{run}_facts"
    env = os.environ.copy()
    env.update(BE11_DB_RUN=run, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONPATH=str(ROOT / "backend/src"))
    # The app's administrative credential is never inherited by test/component processes.
    env = {key: value for key, value in env.items() if not key.startswith("MYSQL_")}
    created = []
    with closing(mysql.connector.connect(**cfg)) as db, db.cursor() as cursor:
        if execute(cursor, "SELECT @@server_uuid, @@version, @@port") != [(UUID, "8.4.11", PORT)]:
            raise RuntimeError("MYSQL_INSTANCE_MISMATCH")
        if execute(cursor, "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME IN (%s,%s)",
                   (meta, facts)):
            raise RuntimeError("SCHEMA_CONFLICT")
        names = tuple(f"be11_{run}_{role}" for role in GRANTS)
        slots = ", ".join(["%s"] * len(names))
        if execute(cursor, f"SELECT User FROM mysql.user WHERE User IN ({slots})", names):
            raise RuntimeError("ACCOUNT_CONFLICT")
        print(json.dumps({"mysql": "8.4.11", "instance": sha256(UUID.encode()).hexdigest()[:16],
                          "meta": meta, "facts": facts, "roles": list(GRANTS)}), flush=True)
        try:
            prepare(cursor, meta, facts)
            for role, tables in GRANTS.items():
                name = f"be11_{run}_{role}"
                grantee = f"'{name}'@'{HOST}'"
                password = token_urlsafe(32)
                execute(cursor, f"CREATE USER {grantee} IDENTIFIED BY %s", (password,))
                created.append(grantee)
                env[f"BE11_ROLE_{role.upper()}"] = password
                schema = facts if role == "facts" else meta
                for table, privileges in tables.items():
                    execute(cursor, f"GRANT {privileges} ON `{schema}`.`{table}` TO {grantee}")
                if len(execute(cursor, f"SHOW GRANTS FOR {grantee}")) != len(tables) + 1:
                    raise RuntimeError("GRANTS_UNVERIFIED")
            command = [sys.executable, "-B", "-m", "pytest", "backend/tests/integration/test_be11_mysql.py",
                       "-q", "--tb=short", "-p", "no:cacheprovider"]
            completed = subprocess.run(command, cwd=ROOT, env=env, timeout=180, check=False)
            evidence = probe(facts, f"be11_{run}_facts", env["BE11_ROLE_FACTS"])
            print(json.dumps({"ontop_probe": evidence}), flush=True)
            return completed.returncode or (1 if evidence["status"] == "FAILED" else 0)
        finally:
            for grantee in created:
                execute(cursor, f"ALTER USER {grantee} ACCOUNT LOCK")
            locked = execute(cursor, f"SELECT COUNT(*) FROM mysql.user WHERE User IN ({slots}) "
                                     "AND account_locked = 'Y'", names)[0][0]
            print(json.dumps({"accounts_locked": locked, "schemas_retained": [meta, facts]}), flush=True)
            if locked != len(created):
                raise RuntimeError("ACCOUNT_LOCK_NOT_VERIFIED")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except mysql.connector.Error as exc:
        sys.exit(f"MYSQL_ERROR_{exc.errno}")
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.exit(exc.args[0] if isinstance(exc, RuntimeError) else "RUN_TIMEOUT")
