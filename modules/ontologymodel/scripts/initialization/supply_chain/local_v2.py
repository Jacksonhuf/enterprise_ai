"""Explicit in-place upgrade of the enrolled T04 demo. Never called on application startup."""
import argparse
import json
from pathlib import Path
import subprocess

from . import initialize as init, v2
from .business_data.extension import SCHEMA
from .business_data.sql import identifier, literal
from .local_02_accounts import MYSQL, admin
from .local_02_activation import protect
from .validation.checks import require
from .validation.local_verify import normalized


INSTANCE = "6b9d0cbbf615f955160ed6962deb98d36435b001c36f73378c7a7c53aa9b713a"
DATABASES = "'ontology_demo_database','cognitive_platform_data'"


def preflight():
    result = admin(f"""SELECT SHA2(@@server_uuid,256), @@port, CURRENT_USER(),
        (SELECT COUNT(*) FROM information_schema.PROCESSLIST WHERE ID<>CONNECTION_ID() AND
          DB IN ({DATABASES},'cognitive_platform_metadata') AND COMMAND<>'Sleep'),
        (SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA IN ({DATABASES})),
        (SELECT COUNT(*) FROM information_schema.VIEW_TABLE_USAGE WHERE TABLE_SCHEMA IN ({DATABASES})),
        (SELECT COUNT(*) FROM information_schema.KEY_COLUMN_USAGE WHERE REFERENCED_TABLE_SCHEMA IN ({DATABASES})
          AND TABLE_SCHEMA<>REFERENCED_TABLE_SCHEMA);""", "preflight")
    require(result == [(INSTANCE, "3306", "root@localhost", "0", "0", "0", "0")], "Unexpected host or dependencies")


def backup(directory):
    preflight()
    directory.mkdir(exist_ok=False)
    for schema in init.load("manifest.json")["schemas"].values():
        dump = subprocess.run([MYSQL.with_name("mysqldump.exe"), "--no-defaults", "--login-path=opt0203_admin",
                               "--protocol=TCP", "--host=127.0.0.1", "--port=3306", "--single-transaction",
                               "--no-tablespaces", "--set-gtid-purged=OFF", "--skip-add-drop-table",
                               "--skip-add-locks", "--skip-triggers", "--hex-blob", "--default-character-set=utf8mb4",
                               schema], capture_output=True, timeout=60, check=True).stdout
        require(b"-- Dump completed on " in dump, "Incomplete backup")
        target = directory / (schema + ".sql.dpapi")
        target.write_bytes(protect(dump))
        require(protect(target.read_bytes(), decrypt=True) == dump, "Backup verification failed")
        print(schema, dump.count(b"CREATE TABLE "), init.digest(dump))
    (directory / "graph.json").write_bytes((init.ROOT / "package/graph_data/projection.json").read_bytes())


def column_sql(column, action):
    nullable = "NULL" if column.nullable else "NOT NULL"
    return f"{action} COLUMN {identifier(column.name)} {column.sql_type} {nullable} COMMENT {literal(column.comment)}"


def delta(schema, names, facts, existing, old_rows, rows):
    """Only add or relax columns, append rows and correct the two reviewed statuses."""
    ddl, writes = [], []
    added = {}
    for name in names:
        spec = SCHEMA[name]
        if name not in existing:
            ddl.append(init.ddl(schema, [name], facts, tables=SCHEMA))
        else:
            before = {c.name: c for c in init.TABLES[name].columns}
            changes = [column_sql(c, "MODIFY" if c.name in before else "ADD")
                       for c in spec.columns if before.get(c.name) != c]
            if changes:
                ddl.append(f"ALTER TABLE {identifier(schema)}.{identifier(name)} " + ", ".join(changes) + ";")
        prior = {r[spec.key]: r for r in old_rows[name]} if name in existing else {}
        added[name] = []
        for row in rows[name]:
            key = row[spec.key]
            original = prior.pop(key, None)
            if original is None:
                added[name].append(row)
                continue
            differences = {k for k, v in row.items() if original.get(k) != v}
            if differences:
                require(name == "customer_orders" and key in ("SO-006", "SO-007") and differences == {"status"}
                        and original["status"] == "OPEN" and row["status"] == "DELIVERED", "Unapproved change")
                writes.append(f"UPDATE {identifier(schema)}.customer_orders SET status='DELIVERED' "
                              f"WHERE order_id={literal(key)} AND status='OPEN';")
        require(not prior, "Deletion not supported")
    sql = init.seed_sql(schema, names, added, tables=SCHEMA)
    writes.append(sql.split("START TRANSACTION;")[1].split("COMMIT;")[0].replace(
        "INSERT INTO ", f"INSERT INTO {identifier(schema)}."))
    return ddl, writes, sum(map(len, added.values()))


def inspect(schema, names, tables, data):
    actual = admin(f"SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE FROM information_schema.COLUMNS "
                   f"WHERE TABLE_SCHEMA='{schema}' ORDER BY TABLE_NAME,ORDINAL_POSITION;", "layout")
    expected = [(name, c.name, c.sql_type.lower(), "YES" if c.nullable else "NO")
                for name in sorted(names) for c in tables[name].columns]
    require(actual == expected, "Unexpected schema " + schema)
    selects = []
    for name in names:
        fields = ",".join(f"CAST({identifier(c.name)} AS CHAR)" for c in tables[name].columns)
        selects.append(f"SELECT '{name}',JSON_ARRAY({fields}) FROM {identifier(schema)}.{identifier(name)} "
                       f"LIMIT {len(data[name]) + 1};")
    records = admin("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY;\n" + "\n".join(selects)
                    + "\nROLLBACK;", "readback")
    index = {n: {r[tables[n].key]: r for r in data[n]} for n in names}
    for name, line in records:
        fields = json.loads(line)
        row = index[name].pop(fields[0])
        for c, value in zip(tables[name].columns, fields, strict=True):
            if c.sql_type in ("INT", "TINYINT(1)") and value is not None:
                value = int(value)
            require(normalized(value, row[c.name], c.sql_type) == row[c.name], f"Mismatch {name}.{c.name}")
    require(not any(index.values()), "Missing rows")
    print(schema, len(names), len(records), "MATCH")


def upgrade(mode, directory):
    files, manifest, rows, *_ = v2.compile_package()
    require(init.compare_output(v2.OUTPUT, files), "Regenerate or review package")
    old = init.load("manifest.json")
    original = init.build_rows(old["observation"])
    preflight()
    ddl, writes = [], []
    for role, names, existing in (("source", list(SCHEMA), init.TABLES), ("facts", manifest["facts"], old["facts"])):
        schema = manifest["schemas"][role]
        if mode == "verify":
            inspect(schema, names, SCHEMA, rows)
            continue
        inspect(schema, existing, init.TABLES, original)
        changes, inserts, count = delta(schema, names, manifest["facts"], existing, original, rows)
        print(role, len(changes), "DDL", count, "inserts", len(inserts)-1, "updates")
        ddl.extend(changes)
        writes.extend(inserts)
    if mode == "apply":
        backup(directory)
        preflight()
        for step in ddl:
            admin("SET SESSION lock_wait_timeout=5;\n" + step, "apply schema delta")
        admin("START TRANSACTION;\n" + "\n".join(writes) + "\nCOMMIT;", "apply business delta")
        upgrade("verify", directory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preview", "verify", "apply"))
    parser.add_argument("--recovery", type=Path)
    args = parser.parse_args()
    if args.mode == "apply" and not args.recovery:
        parser.error("Specify a new private recovery directory")
    upgrade(args.mode, args.recovery)
