"""Explicitly migrate and verify a new BE-13-only schema on the known local instance."""

from contextlib import closing
from hashlib import sha256
import json
import os
from secrets import token_hex, token_urlsafe
import subprocess
import sys

import mysql.connector

from cognitive_platform.config import get_mysql_config
from scripts.poc.abc_val.real_database import HOST, PORT, UUID
from scripts.poc.abc_val.scenario import ROOT
from scripts.poc.be11.isolated_run import GRANTS, MIGRATIONS, execute, statements


def main():
    cfg = get_mysql_config()
    if cfg["host"] not in (HOST, "localhost", "::1") or cfg["port"] != PORT or not cfg["user"] or not cfg["password"]:
        raise RuntimeError("LOCAL_AUTH_CONFIG_UNAVAILABLE")
    cfg.update(host=HOST, database=None, connection_timeout=5, autocommit=True, allow_local_infile=False)
    run = token_hex(4)
    schema = f"ecp_be13_{run}_meta"
    roles = {role: permissions for role, permissions in GRANTS.items() if role != "facts"}
    roles.update(a4={"a4_search_projection": "SELECT, INSERT, UPDATE"}, b32={"b32_version": "SELECT, INSERT"},
                 c1={"c1_source": "SELECT, INSERT", "c1_resource": "SELECT, INSERT", "c1_resource_origin": "SELECT"})
    names = tuple(f"be13_{run}_{role}" for role in roles)
    slots = ", ".join(["%s"] * len(names))
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("MYSQL_")}
    env.update(BE13_DB_RUN=run, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONPATH=str(ROOT / "backend/src"))
    with closing(mysql.connector.connect(**cfg)) as db, db.cursor() as cursor:
        if execute(cursor, "SELECT @@server_uuid, @@version, @@port") != [(UUID, "8.4.11", PORT)]:
            raise RuntimeError("MYSQL_INSTANCE_MISMATCH")
        if execute(cursor, "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s", (schema,)):
            raise RuntimeError("SCHEMA_CONFLICT")
        if execute(cursor, f"SELECT User FROM mysql.user WHERE User IN ({slots})", names):
            raise RuntimeError("ACCOUNT_CONFLICT")
        print(json.dumps({"mysql": "8.4.11", "instance": sha256(UUID.encode()).hexdigest()[:16],
                          "schema": schema, "roles": roles}), flush=True)
        created = []
        try:
            execute(cursor, f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
            execute(cursor, f"USE `{schema}`")
            digests = {}
            for path in (*MIGRATIONS, "a4/001_create_a4_search_projection.sql", "c1/001_create_c1_metadata.sql",
                         "a1_a2_a3/003_allow_b32_binding.sql", "b32/001_create_b32_versions.sql"):
                raw = (ROOT / "scripts/migrations" / path).read_bytes()
                for sql in statements(raw.decode("utf-8")):
                    execute(cursor, sql)
                digests[path] = sha256(raw).hexdigest()
            print(json.dumps({"migrations": digests}), flush=True)
            for name, (role, tables) in zip(names, roles.items(), strict=True):
                grantee = f"'{name}'@'{HOST}'"
                password = token_urlsafe(32)
                execute(cursor, f"CREATE USER {grantee} IDENTIFIED BY %s", (password,))
                created.append(grantee)
                env[f"BE13_ROLE_{role.upper()}"] = password
                for table, permissions in tables.items():
                    execute(cursor, f"GRANT {permissions} ON `{schema}`.`{table}` TO {grantee}")
                if len(execute(cursor, f"SHOW GRANTS FOR {grantee}")) != len(tables) + 1:
                    raise RuntimeError("GRANTS_UNVERIFIED")
            return subprocess.run(
                [sys.executable, "-B", "-m", "pytest", "backend/tests/integration/test_be13_mysql.py",
                 "-q", "-s", "--tb=short", "-p", "no:cacheprovider"],
                cwd=ROOT, env=env, timeout=400, check=False,
            ).returncode
        finally:
            for grantee in created:
                execute(cursor, f"ALTER USER {grantee} ACCOUNT LOCK")
            locked = execute(cursor, f"SELECT COUNT(*) FROM mysql.user WHERE User IN ({slots}) "
                                     "AND account_locked = 'Y'", names)[0][0]
            print(json.dumps({"accounts_locked": locked, "schema_retained": schema}), flush=True)
            if locked != len(created):
                raise RuntimeError("ACCOUNT_LOCK_NOT_VERIFIED")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except mysql.connector.Error as exc:
        sys.exit(f"MYSQL_ERROR_{exc.errno}")
    except subprocess.TimeoutExpired:
        sys.exit("RUN_TIMEOUT")
    except RuntimeError as exc:
        sys.exit(exc.args[0])
