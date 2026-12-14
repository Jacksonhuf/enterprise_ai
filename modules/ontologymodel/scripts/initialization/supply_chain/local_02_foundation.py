"""T04-05A offline admission plan and optional local management schema readback."""

import argparse
import json
import sys
from getpass import getpass

import mysql.connector

from .initialize import ROOT, check_inputs, compare_output, digest, load
from .validation.checks import require
from .validation.local_verify import management_layout, query, verify_management


def dry_run(scope):
    evidence, files = check_inputs()
    require(digest(files["manifest.json"]) == scope["release_manifest_sha256"],
            "Release manifest differs from the LOCAL-01 baseline")
    require(compare_output(ROOT / "package", files), "Existing package differs from the LOCAL-01 baseline")
    release = json.loads(files["manifest.json"])
    plan = json.loads(files["metadata/plan.json"])
    require(plan["target"] == scope["mysql"]["new_metadata_schema"], "Management target differs")
    resources = {record["key"]: record for record in json.loads(files["metadata/resources.json"])["resources"]}
    relation = resources["facts.work_center_shifts"]
    graph = resources["graph.supply-chain"]
    sql = files["metadata/02-reused-migrations.sql"].decode("utf-8")
    return {
        "status": "CANDIDATE",
        "release": release["version"],
        "release_manifest_sha256": scope["release_manifest_sha256"],
        "management": {"database": plan["target"], "migration_files": len(plan["changes"]),
                       "schema_readback": "NOT_RUN", "owning_service_readback": "NOT_RUN"},
        "b1": {"domain": release["ontology"]["domain"], "model": release["ontology"]["model"],
               "version": release["ontology"]["version"], **evidence["model"], "registration": "NOT_RUN"},
        "c1": {"relational": {key: relation[key] for key in ("key", "schema", "table", "primary_key", "origins")},
               "graph": {key: graph[key] for key in ("key", "scope", "database", "origins")},
               "registration": "NOT_RUN"},
    }, sql


def read_management(connection, target, current_user, sql):
    with connection.cursor() as cursor:
        server = query(cursor, "SELECT LEFT(SHA2(@@server_uuid, 256), 12), @@port, @@lower_case_table_names, "
                               "DATABASE(), CURRENT_USER()")
        expected = (target["expected_historical_uuid_sha256_prefix"], target["port"], 1,
                    target["new_metadata_schema"], current_user)
        require(server == [expected], "MySQL instance, database, or authenticated account differs")
        role, version = query(cursor, "SELECT CURRENT_ROLE(), VERSION()")[0]
        count = verify_management(cursor, target["new_metadata_schema"], sql)
    columns, checks = management_layout(sql)
    return {"server_fingerprint": expected[0], "mysql_version": version,
            "authenticated_account_matched": True, "role_active": role != "NONE", "tables": count,
            "columns": sum(map(len, columns.values())), "checks": len(checks)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("dry-run", help="Check the package and show the intended candidate scope offline")
    verify = commands.add_parser("verify-management", help="Read only the approved local MySQL schema")
    verify.add_argument("--mysql-user", required=True, help="Approved account for local schema inspection")
    verify.add_argument("--confirm-current-user", required=True, help="Exact approved MySQL user@host identity")
    args = parser.parse_args(argv)
    if args.command == "verify-management" and not sys.stdin.isatty():
        parser.error("Use an approved local terminal for hidden credential entry")
    try:
        scope = load("validation/LOCAL-01_SCOPE.json")
        result, sql = dry_run(scope)
        if args.command == "verify-management":
            target = scope["mysql"]
            require(target["host"] == "127.0.0.1", "Only local loopback is supported")
            with mysql.connector.connect(host=target["host"], port=target["port"],
                                         database=target["new_metadata_schema"], user=args.mysql_user,
                                         password=getpass("Local MySQL password: "), connection_timeout=5,
                                         read_timeout=5, write_timeout=5) as connection:
                connection.start_transaction(readonly=True)
                result["management"]["schema_readback"] = read_management(
                    connection, target, args.confirm_current_user, sql)
                connection.rollback()
    except mysql.connector.Error as error:
        parser.exit(1, f"MySQL readback failed ({type(error).__name__}). Check local access.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Foundation check failed: {error}\n")
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
