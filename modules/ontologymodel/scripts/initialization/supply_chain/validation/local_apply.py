"""Interactive LOCAL-01 cutover for the authenticated, approved local targets only."""

import csv
import json
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

import mysql.connector
from neo4j import GraphDatabase
from neo4j.exceptions import AuthError

from ..business_data.schema import TABLES
from ..business_data.seed import build_rows
from ..business_data.sql import identifier
from ..graph_data.projection import project, stage_graph
from ..initialize import ROOT
from ..initialize import check_inputs, compare_output, load
from .checks import require, validate_source
from .local_preflight_dialog import graph_probe, mysql_probe, show
from .local_verify import business_layout, read_new_rows, verify_graph, verify_management


BACKUP = Path.home() / Path("AppData/Local/T04Backups/LOCAL-01-20261211")
GRAPH_SHA = "a781b7a94ae76ccef41b67025f892d2d9fcee546e63b0e86907c06c2df3819a9"
MYSQL_BIN = Path("C:/Program Files/MySQL/MySQL Server 8.4/bin")
SCOPE = load("validation/LOCAL-01_SCOPE.json")
EXPECTED_GRAPH = (67, 1, 0, 0, 83, 0)
BLANK_DEPS = ("foreign_keys", "view_dependencies", "triggers", "programs")


def assert_mysql(result, *, reuse_management=False):
    identity, = result["instance"]
    require(identity == {"mysql_version": "8.4.11", "port": 3306, "case_mode": 1,
                         "server_uuid_sha256_prefix": SCOPE["mysql"]["expected_historical_uuid_sha256_prefix"]},
            "MySQL 实例和批准范围不一致")
    targets = SCOPE["mysql"]["schemas"]
    schemas = {item["schema"] for item in targets}
    if reuse_management:
        schemas.add(SCOPE["mysql"]["new_metadata_schema"])
    require({row["SCHEMA_NAME"] for row in result["schemas"]} == schemas,
            "MySQL 正式管理库存在性或业务库范围变化")
    locals_only = SCOPE["mysql"]["new_metadata_schema"] if reuse_management else None
    foreign_keys = [row for row in result["foreign_keys"] if not locals_only or
                    row["TABLE_SCHEMA"] != locals_only or row["REFERENCED_TABLE_SCHEMA"] != locals_only]
    require(not foreign_keys and not any(result[key] for key in BLANK_DEPS if key != "foreign_keys"),
            "MySQL 外部依赖或其他对象已出现")
    for item in targets:
        objects = {(row["TABLE_NAME"], row["TABLE_TYPE"], row["ENGINE"]) for row in result["tables"]
                   if row["TABLE_SCHEMA"] == item["schema"]}
        require(objects == {(table, "BASE TABLE", "InnoDB") for table in item["replace"]},
                "MySQL 实际表白名单变化")


def assert_legacy(scope_counts, relationship_counts, legacy_batch):
    expected = (
        *[scope_counts[name] for name in ("old_entity_count", "old_batch_count", "new_namespace_count", "outside_count")],
        relationship_counts["old_internal_edges"], relationship_counts["boundary_edges"],
    )
    require(expected == EXPECTED_GRAPH, "专用 Neo4j 图对象范围和认证预检不一致")
    require(legacy_batch == {"expected_dataset_markers": 1,
                             "batch_ids": [SCOPE["neo4j"]["legacy_batch_unconfirmed"]]},
            "专用 Neo4j 图的历史批次已变化")


def file_sha(path):
    with path.open("rb") as stream:
        from hashlib import file_digest
        return file_digest(stream, "sha256").hexdigest()


@contextmanager
def credentials_for_mysql_tools(user, password):
    """Use a short-lived, owner-only MySQL option file. Never pass secrets on a command line."""
    with TemporaryDirectory(prefix="t04-mysql-local-") as sandbox:
        identity = subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"], creationflags=0x08000000)
        sid = list(csv.reader(identity.decode(errors="replace").splitlines()))[0][-1]
        require(re.fullmatch(r"S-\d+(?:-\d+)+", sid) is not None, "无法核实本机凭据文件所有者")
        subprocess.run(["icacls.exe", sandbox, "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=0x08000000)
        def quoted(value):
            require(not any(c in value for c in ("\r", "\n", "\x00")), "本机连接凭据格式不受支持")
            return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

        options = Path(sandbox) / "client.ini"
        with options.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write("[client]\nprotocol=TCP\nhost=127.0.0.1\nport=3306\n")
            stream.write(f"user={quoted(user)}\npassword={quoted(password)}\n")
        yield f"--defaults-file={options}"


def mysql_tool(name, option, *args, sql_file=None):
    stream = sql_file.open("rb") if sql_file is not None else None
    try:
        result = subprocess.run([str(MYSQL_BIN / f"{name}.exe"), option, "--no-login-paths", *args],
                                stdin=stream or subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                check=False, creationflags=0x08000000)
    finally:
        if stream is not None:
            stream.close()
    if result.returncode:
        safe = re.search(rb"(ERROR|Got error) (\d+)(?: \([A-Z0-9]+\))?(?: at line (\d+))?", result.stderr)
        code = "" if safe is None else safe.group(0).decode("ascii")
        raise RuntimeError(f"{name} 退出 {result.returncode} {code}".strip())


def create_mysql_backups(option, directory):
    backups = {}
    for item in SCOPE["mysql"]["schemas"]:
        schema, tables = item["schema"], item["replace"]
        archive = directory / (schema + ".sql")
        require(not archive.exists(), f"{schema} 备份文件已存在")
        mysql_tool("mysqldump", option, "--single-transaction", "--no-tablespaces", "--set-gtid-purged=OFF",
                   "--skip-add-drop-table", "--skip-add-locks", "--skip-triggers", "--default-character-set=utf8mb4",
                   f"--result-file={archive}", schema, *tables)
        actual = set()
        ended = False
        with archive.open("rb") as stream:
            for line in stream:
                definition = re.match(rb"^CREATE TABLE \x60([a-z0-9_]+)\x60", line)
                if definition:
                    actual.add(definition.group(1).decode("ascii"))
                ended |= line.startswith(b"-- Dump completed on ")
        require(actual == set(tables) and ended, f"{schema} 归档范围或完整标记不符合")
        backups[schema] = {"sha256": file_sha(archive), "bytes": archive.stat().st_size, "tables": len(tables),
                           "file": str(archive)}
    return backups


def verified_mysql(user, password, expected):
    from mysql.connector import connect
    manifest = load("manifest.json")
    source, facts_schema, management = (manifest["schemas"][name] for name in ("source", "facts", "metadata"))
    facts = tuple(manifest["facts"])
    with connect(host="127.0.0.1", port=3306, user=user, password=password, connection_timeout=5) as conn:
        conn.start_transaction(consistent_snapshot=True, isolation_level="REPEATABLE READ", readonly=True)
        with conn.cursor() as cur:
            count = verify_management(cur, management, (ROOT / "package/metadata/02-reused-migrations.sql").read_text(encoding="utf-8"))
            business_layout(cur, source, tuple(TABLES), facts)
            business_layout(cur, facts_schema, facts, facts)
            original = read_new_rows(cur, source, expected, TABLES)
            platform = read_new_rows(cur, facts_schema, expected, facts)
        conn.rollback()
    validate_source(original, facts)
    require(all(original[table] == platform[table] for table in facts), "两个 MySQL 库共有表内容不一致")
    for name, rows in original.items():
        key = TABLES[name].key
        by_key = {row[key]: row for row in rows}
        original[name] = [by_key[row[key]] for row in expected[name]]
    return original, {"source_tables": len(original), "source_rows": sum(map(len, original.values())),
                      "facts_tables": len(platform), "facts_rows": sum(map(len, platform.values())),
                      "management_tables": count}


def apply_mysql(option, user, password, journal, *, reuse_management):
    package = ROOT / "package"
    if reuse_management:
        journal["management"] = "REUSED_VERIFIED"
    else:
        for file in ("01-create-target.sql", "02-reused-migrations.sql"):
            mysql_tool("mysql", option, "--default-character-set=utf8mb4", sql_file=package / "metadata" / file)
        journal["management"] = "APPLIED"
    with mysql.connector.connect(host="127.0.0.1", port=3306, user=user, password=password,
                                 connection_timeout=5, autocommit=True) as connection:
        with connection.cursor() as cursor:
            for item, files in zip(SCOPE["mysql"]["schemas"],
                                   (("01-source-schema.sql", "02-source-seed.sql"),
                                    ("03-facts-schema.sql", "04-facts-seed.sql")), strict=True):
                schema = item["schema"]
                # Account for partial DDL by recording the exact schema before the first statement.
                journal["mysql_touched"].append(schema)
                qualified = [identifier(schema) + "." + identifier(table) for table in item["replace"]]
                cursor.execute("DROP TABLE " + ", ".join(qualified))
                for file in files:
                    mysql_tool("mysql", option, "--default-character-set=utf8mb4", sql_file=package / "business_data" / file)


def restore_mysql(option, user, password, journal):
    """Restore whitelisted business targets if their cutover failed before the graph began."""
    manifest = load("manifest.json")
    with mysql.connector.connect(host="127.0.0.1", port=3306, user=user, password=password, autocommit=True) as connection:
        with connection.cursor() as cursor:
            for schema in reversed(journal["mysql_touched"]):
                item = next(entry for entry in SCOPE["mysql"]["schemas"] if entry["schema"] == schema)
                archive = Path(journal["mysql_backup"][schema]["file"])
                require(file_sha(archive) == journal["mysql_backup"][schema]["sha256"], "恢复前备份哈希不匹配")
                tables = reversed(tuple(TABLES) if schema == manifest["schemas"]["source"] else manifest["facts"])
                allowed = set(item["replace"] + item["create"])
                for name in tables:
                    if name in allowed:
                        cursor.execute(f"DROP TABLE IF EXISTS {identifier(schema)}.{identifier(name)}")
                mysql_tool("mysql", option, "--default-character-set=utf8mb4", f"--database={schema}", sql_file=archive)
                cursor.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s", (schema,))
                require({name for name, in cursor.fetchall()} == set(item["replace"]), "恢复后实际表名单不匹配")
                journal["mysql_restored"].append(schema)


def apply_graph(user, password, database, graph, plan):
    from ..graph_data.projection import statements
    precheck = statements_for_preflight()

    def replace(tx):
        verified = [tx.run(statement).single(strict=True).data() for statement in precheck]
        assert_legacy(verified[0], verified[2], verified[1])
        # DELETE rather than DETACH DELETE ensures unexpected references fail the transaction.
        for cypher, count in (
            ("MATCH (:BE04Entity)-[r]->(:BE04Entity) DELETE r RETURN count(*) AS n", 83),
            ("MATCH (n:BE04Entity) DELETE n RETURN count(*) AS n", 67),
            ("MATCH (n:BE04LoadBatch {dataset:'be04-supply-chain'}) WHERE n.batch_id=$batch "
             "DELETE n RETURN count(*) AS n", 1),
        ):
            actual = tx.run(cypher, batch=SCOPE["neo4j"]["legacy_batch_unconfirmed"]).single(strict=True)
            require(actual["n"] == count, "删除范围与认证批次范围不同")
        stage_graph(tx, plan)
        return verify_graph(tx, graph)

    with GraphDatabase.driver("bolt://127.0.0.1:7687", auth=(user, password), connection_timeout=5,
                              max_transaction_retry_time=0) as driver:
        with driver.session(database=database) as session:
            for schema in statements(graph)["schema"]:
                session.run(schema["query"], schema["parameters"]).consume()
            counts = session.execute_write(replace)
            require(session.execute_read(verify_graph, graph) == counts, "图提交后的回读计数不一致")
    return counts


def statements_for_preflight():
    from .local_preflight_dialog import statements
    return statements("LOCAL-01_neo4j_preflight.cypher", "//")[1:4]


def valid_resume(previous):
    old = json.loads(previous.read_text(encoding="utf-8"))
    schemas = {item["schema"] for item in SCOPE["mysql"]["schemas"]}
    require(old["stage"] == "MYSQL_VERIFY" and old["status"] == "BLOCKED" and old["management"] == "APPLIED"
            and set(old["mysql_touched"]) == schemas == set(old["mysql_restored"])
            and "neo4j" not in old, "续跑前必须证明两个业务库已恢复且图库未替换")
    for schema in schemas:
        backup = old["mysql_backup"][schema]
        archive = Path(backup.get("file", BACKUP / (schema + ".sql")))
        require(file_sha(archive) == backup["sha256"], "上次归档哈希不匹配")


def run_apply(values, output, queue, *, resume=None):
    user, password, graph_user, graph_password, database = values
    journal = {"stage": "START", "mysql_touched": [], "mysql_restored": [], "status": "BLOCKED"}
    try:
        require(not output.exists(), "本次执行证据已存在")
        require(database == "neo4j", "本轮批准的专用图数据库名为 neo4j")
        release = ROOT / "package/manifest.json"
        require(file_sha(release) == SCOPE["release_manifest_sha256"], "审批后的工程清单已变化")
        _, compiled = check_inputs()
        require(compare_output(ROOT / "package", compiled), "审批后的工程文件已变化")
        require(file_sha(BACKUP / "neo4j.dump") == GRAPH_SHA, "已查验图备份不存在或哈希变化")
        journal["stage"] = "MYSQL_PREFLIGHT"
        reuse_management = resume is not None
        if reuse_management:
            valid_resume(resume)
        assert_mysql(mysql_probe(user, password), reuse_management=reuse_management)
        if reuse_management:
            with mysql.connector.connect(host="127.0.0.1", port=3306, user=user, password=password,
                                         connection_timeout=5) as connection:
                connection.start_transaction(readonly=True)
                with connection.cursor() as cur:
                    management = SCOPE["mysql"]["new_metadata_schema"]
                    require(verify_management(cur, management, compiled["metadata/02-reused-migrations.sql"].decode()) == 29,
                            "续跑前须验证已创建的正式管理库")
                connection.rollback()
            journal["management"] = "REUSED_VERIFIED"
        journal["stage"] = "NEO4J_PREFLIGHT"
        current = graph_probe(graph_user, graph_password, database)
        assert_legacy(current["scope_counts"][0], current["relationship_counts"][0], current["legacy_batch"][0])
        journal["stage"] = "MYSQL_BACKUP"
        directory = Path(mkdtemp(dir=BACKUP, prefix="mysql-retry-")) if reuse_management else BACKUP
        with credentials_for_mysql_tools(user, password) as option:
            journal["mysql_backup"] = create_mysql_backups(option, directory)
            assert_mysql(mysql_probe(user, password), reuse_management=reuse_management)
            journal["stage"] = "MYSQL_APPLY"
            try:
                apply_mysql(option, user, password, journal, reuse_management=reuse_management)
                journal["stage"] = "MYSQL_VERIFY"
                expected = build_rows(load("manifest.json")["observation"])
                original, journal["mysql"] = verified_mysql(user, password, expected)
                candidate = project(original, load("manifest.json"))
                require(candidate == json.loads(compiled["graph_data/projection.json"]), "实际 MySQL 投影与已审图工件不同")
            except Exception:
                if journal["mysql_touched"]:
                    restore_mysql(option, user, password, journal)
                raise
        journal["stage"] = "GRAPH_APPLY"
        nodes, relations = apply_graph(graph_user, graph_password, database, candidate,
                                       json.loads(compiled["graph_data/neo4j-parameters.json"]))
        journal["neo4j"] = {"nodes": nodes, "relationships": relations, "database": database, "backup_sha256": GRAPH_SHA}
        journal.update(status="PASS", stage="VERIFIED")
    except AuthError as error:
        journal["error"] = "Neo4j 认证被拒绝"
        journal["neo4j_error_code"] = error.code
    except (ValueError, RuntimeError) as error:
        journal["error"] = str(error)
    except Exception as error:
        journal["error"] = type(error).__name__
        if isinstance(error, mysql.connector.Error):
            journal["mysql_error_code"] = error.errno
    try:
        with output.open("x", encoding="utf-8") as stream:
            json.dump(journal, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except OSError:
        queue.put("无法保存执行记录。请通知 Codex 检查本机状态。")
        return
    if journal["status"] == "PASS":
        queue.put(None)
    elif journal.get("neo4j_error_code") and journal["stage"] == "NEO4J_PREFLIGHT":
        queue.put("MySQL 预检已通过，Neo4j 拒绝登录。请用本机 Neo4j Browser 验证同一账号后重试。")
    else:
        queue.put(f"任务在 {journal['stage']} 停止。请通知 Codex 查看执行记录。")


if __name__ == "__main__":
    from argparse import ArgumentParser
    from functools import partial
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--resume-journal", type=Path)
    args = parser.parse_args()
    show(args.output, operation=partial(run_apply, resume=args.resume_journal), apply=True)
