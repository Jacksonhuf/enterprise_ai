"""Read back an authorized LOCAL-01 deployment. This module only issues read queries."""

import argparse
import json
import re
import sys
from datetime import timedelta
from decimal import Decimal
from getpass import getpass

from ..business_data.schema import TABLES
from ..business_data.seed import build_rows
from ..business_data.sql import constraints, identifier
from ..graph_data.projection import project
from ..initialize import ROOT, compare_output, check_inputs, load
from .checks import require, validate_source


PACKAGE = ROOT / "package"
COLUMN = re.compile(
    r"^    (\w+)\s+((?:CHAR|VARCHAR|VARBINARY|BINARY|BIGINT|SMALLINT|INT|TINYINT|BOOLEAN|DATETIME|"
    r"JSON|BLOB|MEDIUMBLOB|LONGBLOB|TEXT|MEDIUMTEXT|LONGTEXT|ENUM)(?:\([^()\n]*\))?(?: UNSIGNED)?)",
    re.IGNORECASE | re.MULTILINE,
)
CREATE = re.compile(r"^CREATE TABLE (?:IF NOT EXISTS )?(\w+) \(\n(.*?)^\)", re.MULTILINE | re.DOTALL)


def management_layout(sql):
    layout = {}
    checks = set()
    for name, body in CREATE.findall(sql):
        layout[name] = tuple((col, mysql_type(kind)) for col, kind in COLUMN.findall(body))
        checks.update(re.findall(r"\bCONSTRAINT (\w+) CHECK\b", body))
        anonymous = re.findall(r"(?m)^\s*CHECK\s*\(", body)
        checks.update(f"{name}_chk_{number}" for number in range(1, len(anonymous) + 1))
    checks.update(re.findall(r"\bADD CONSTRAINT (\w+) CHECK\b", sql))
    checks.difference_update(re.findall(r"\bDROP CHECK (\w+)\b", sql))
    return layout, checks


def mysql_type(kind):
    if kind.upper() == "BOOLEAN":
        return "tinyint(1)"
    if kind.upper().startswith("ENUM("):
        return "enum" + re.sub(r"',\s+'", "','", kind[4:])
    return kind.lower()


def query(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchall()


def verify_management(cur, schema, sql):
    expected, checks = management_layout(sql)
    tables = query(cur, "SELECT TABLE_NAME, TABLE_TYPE, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s",
                   (schema,))
    require(set(tables) == {(name, "BASE TABLE", "InnoDB") for name in expected}, f"{schema}: table layout differs")
    columns = query(cur, "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME, ORDINAL_POSITION", (schema,))
    actual_columns = {}
    for table, name, kind in columns:
        actual_columns.setdefault(table, []).append((name, kind))
    for table, layout in expected.items():
        actual = tuple(actual_columns.get(table, ()))
        if actual != layout:
            missing = sorted(set(layout) - set(actual))
            unexpected = sorted(set(actual) - set(layout))
            raise ValueError(f"{schema}.{table}: column layout differs; missing={missing}; unexpected={unexpected}")
    actual = query(cur, "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                   "WHERE TABLE_SCHEMA=%s AND CONSTRAINT_TYPE='CHECK'", (schema,))
    names = {name for name, in actual}
    if names != checks:
        raise ValueError(f"{schema}: CHECK constraints differ; missing={sorted(checks - names)}; "
                         f"unexpected={sorted(names - checks)}")
    ddl = dict(CREATE.findall(sql))
    primary = query(cur, "SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE TABLE_SCHEMA=%s AND CONSTRAINT_NAME='PRIMARY' ORDER BY TABLE_NAME,ORDINAL_POSITION",
                    (schema,))
    expected_primary = []
    for name, body in sorted(ddl.items()):
        key = re.search(r"^\s*PRIMARY KEY \(([\w, ]+)\)", body, re.MULTILINE)
        columns = [col.strip() for col in key[1].split(",")] if key else re.findall(
            r"^    (\w+)[^\n]*\bPRIMARY KEY\b", body, re.MULTILINE
        )
        expected_primary.extend((name, col) for col in columns)
    require(primary == expected_primary, f"{schema}: primary keys differ")
    keys = query(cur, "SELECT TABLE_NAME,COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME "
                 "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=%s "
                 "AND REFERENCED_TABLE_SCHEMA=%s", (schema, schema))
    foreign = set()
    for name, body in ddl.items():
        for left, target, right in re.findall(
            r"FOREIGN KEY \(([\w, ]+)\)\s+REFERENCES (\w+) \(([\w, ]+)\)", body
        ):
            foreign.update((name, a.strip(), target, b.strip()) for a, b in zip(left.split(","), right.split(","), strict=True))
    require(set(keys) == foreign, f"{schema}: foreign keys differ")
    return len(expected)


def normalized(actual, expected, sql_type):
    if actual is None:
        return None
    if sql_type.startswith("DECIMAL"):
        # Compare like-for-like value while preserving the seed's representation for the graph projection.
        return expected if expected is not None and Decimal(actual) == Decimal(expected) else str(actual)
    if sql_type == "JSON":
        return json.loads(actual) if isinstance(actual, (str, bytes)) else actual
    if sql_type == "TIME" and isinstance(actual, timedelta):
        seconds = int(actual.total_seconds())
        return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"
    if sql_type in ("DATE", "TIME", "DATETIME") and not isinstance(actual, str):
        return actual.isoformat().replace("T", " ")
    return actual


def business_layout(cur, schema, names, facts):
    tables = query(cur, "SELECT TABLE_NAME, TABLE_TYPE, ENGINE, TABLE_COLLATION, TABLE_COMMENT "
                   "FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s", (schema,))
    require(set(tables) == {(name, "BASE TABLE", "InnoDB", "utf8mb4_0900_bin", TABLES[name].comment)
                            for name in names}, f"{schema}: table inventory/comments differ")
    for name in names:
        adapted = (schema, name)
        spec = TABLES[name]
        columns = query(cur, "SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_COMMENT "
                        "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s "
                        "ORDER BY ORDINAL_POSITION", adapted)
        require(columns == [(col.name, col.sql_type.lower(), "YES" if col.nullable else "NO", col.comment)
                            for col in spec.columns], f"{schema}.{name}: column definitions differ")
        primary = query(cur, "SELECT COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
                        "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND CONSTRAINT_NAME='PRIMARY' "
                        "ORDER BY ORDINAL_POSITION", adapted)
        require(primary == [(spec.key,)], f"{schema}.{name}: primary key differs")
        unique = query(cur, "SELECT INDEX_NAME, COLUMN_NAME FROM information_schema.STATISTICS "
                       "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND NON_UNIQUE=0 AND INDEX_NAME<>'PRIMARY' "
                       "ORDER BY INDEX_NAME,SEQ_IN_INDEX", adapted)
        grouped = {}
        for index, column in unique:
            grouped.setdefault(index, []).append(column)
        require({tuple(cols) for cols in grouped.values()} == set(spec.unique),
                f"{schema}.{name}: unique keys differ")
        foreign = query(cur, "SELECT COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                        "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s "
                        "AND REFERENCED_TABLE_SCHEMA=TABLE_SCHEMA", adapted)
        require(set(foreign) == set(constraints(name, names, facts)), f"{schema}.{name}: foreign keys differ")


def read_new_rows(cur, schema, expected, names):
    result = {}
    for name in names:
        spec = TABLES[name]
        known = {row[spec.key]: row for row in expected[name]}
        columns = ", ".join(identifier(col.name) for col in spec.columns)
        rows = query(cur, f"SELECT {columns} FROM {identifier(schema)}.{identifier(name)} "
                     f"ORDER BY {identifier(spec.key)} LIMIT {len(known) + 1}")
        require(set(known) == {row[0] for row in rows} and len(rows) == len(known), f"{schema}.{name}: keys differ")
        result[name] = []
        for raw in rows:
            seed = known[raw[0]]
            row = {col.name: normalized(value, seed[col.name], col.sql_type)
                   for col, value in zip(spec.columns, raw, strict=True)}
            require(row == seed, f"{schema}.{name}: content differs")
            result[name].append(row)
    return result


def verify_graph(tx, expected):
    meta = {key: expected[key] for key in ("dataset", "batch", "model_version", "projection_sha256")}
    by_iri = {node["iri"]: (set(node["labels"]) | {"T04SupplyChain"},
                           {**node["properties"], **meta, "iri": node["iri"]}) for node in expected["nodes"]}
    rows = tx.run("MATCH (n:T04SupplyChain) RETURN n.iri AS iri, labels(n) AS labels, properties(n) AS props "
                  "LIMIT $limit", limit=len(by_iri) + 1).data()
    require(len(rows) == len(by_iri), "Neo4j node count differs")
    require({row["iri"]: (set(row["labels"]), row["props"]) for row in rows} == by_iri, "Neo4j node content differs")
    by_iri = {edge["iri"]: (edge["start"], edge["end"], edge["type"],
                           {**meta, "iri": edge["iri"], "source_table": edge["table"], "source_key": edge["key"]})
              for edge in expected["relationships"]}
    rows = tx.run("MATCH (a)-[r]->(b) WHERE a:T04SupplyChain OR b:T04SupplyChain "
                  "RETURN r.iri AS iri, a.iri AS start, b.iri AS end, type(r) AS kind, properties(r) AS props LIMIT $limit",
                  limit=len(by_iri) + 1).data()
    require(len(rows) == len(by_iri), "Neo4j relationship count or boundary differs")
    require({row["iri"]: (row["start"], row["end"], row["kind"], row["props"]) for row in rows} == by_iri,
            "Neo4j relationship content differs")
    old = tx.run("MATCH (n) WHERE n:BE04Entity OR n:BE04LoadBatch RETURN count(n) AS count").single(strict=True)
    require(old["count"] == 0, "Legacy graph objects remain")
    return len(expected["nodes"]), len(expected["relationships"])


def main(argv=None):
    import mysql.connector
    from neo4j import GraphDatabase, READ_ACCESS
    from neo4j.exceptions import Neo4jError

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql-user", required=True)
    parser.add_argument("--mysql-target-fingerprint", required=True,
                        help="12-character server UUID SHA-256 prefix from the approved preflight")
    parser.add_argument("--neo4j-user", required=True)
    parser.add_argument("--neo4j-database", required=True)
    args = parser.parse_args(argv)
    if not sys.stdin.isatty():
        parser.error("Run in an approved interactive local terminal for hidden credential entry")
    manifest, scope = load("manifest.json"), load("validation/LOCAL-01_SCOPE.json")
    try:
        _, files = check_inputs()
        require(compare_output(PACKAGE, files), "Offline package differs from approved version")
        source, facts, management = (manifest["schemas"][name] for name in ("source", "facts", "metadata"))
        selected = tuple(manifest["facts"])
        seed = build_rows(manifest["observation"])
        with mysql.connector.connect(host=scope["mysql"]["host"], port=scope["mysql"]["port"], user=args.mysql_user,
                                     password=getpass("MySQL read-only password: "), connection_timeout=5) as database:
            database.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
            with database.cursor() as cur:
                server = query(cur, "SELECT LEFT(SHA2(@@server_uuid, 256), 12), @@port, @@lower_case_table_names")
                require(server == [(args.mysql_target_fingerprint, scope["mysql"]["port"], 1)], "MySQL instance differs")
                count = verify_management(cur, management, files["metadata/02-reused-migrations.sql"].decode())
                business_layout(cur, source, tuple(TABLES), selected)
                business_layout(cur, facts, selected, selected)
                original = read_new_rows(cur, source, seed, TABLES)
                platform = read_new_rows(cur, facts, seed, selected)
            database.rollback()
        validate_source(original, selected)
        require(all(original[name] == platform[name] for name in selected), "Shared data differs")
        # Same row order as the export, but every field now comes from authenticated MySQL readback.
        ordered = {}
        for name, rows in original.items():
            key = TABLES[name].key
            by_key = {row[key]: row for row in rows}
            ordered[name] = [by_key[expected[key]] for expected in seed[name]]
        observed = project(ordered, manifest)
        require(observed == json.loads(files["graph_data/projection.json"]), "MySQL/graph source projection differs")
        with GraphDatabase.driver(f"bolt://{scope['neo4j']['host']}:{scope['neo4j']['bolt_port']}",
                                  auth=(args.neo4j_user, getpass("Neo4j read-only password: ")),
                                  connection_timeout=5) as driver:
            with driver.session(database=args.neo4j_database, default_access_mode=READ_ACCESS) as session:
                nodes, edges = session.execute_read(verify_graph, observed)
        print(json.dumps({"status": "PASS", "management_tables": count, "source_tables": len(original),
                          "source_rows": sum(map(len, original.values())), "facts_tables": len(platform),
                          "facts_rows": sum(map(len, platform.values())), "graph_nodes": nodes, "graph_edges": edges}))
    except (mysql.connector.Error, Neo4jError) as error:
        parser.exit(1, f"Database check failed ({type(error).__name__}). Inspect access locally.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
