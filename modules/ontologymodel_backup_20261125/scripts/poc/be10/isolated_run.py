"""BE-10 approved, interactive, isolated MySQL and Ontop validation."""

import argparse
from contextlib import closing, redirect_stdout
from getpass import GetPassWarning, getpass
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
import warnings

import mysql.connector

from scripts.poc.be10 import run as poc
from cognitive_platform.domains.c_resources.c2_model import C2Error
from cognitive_platform.domains.c_resources.c2_obda import compile_config


ROOT = Path(__file__).resolve().parents[3]
ONTOP = Path("C:/ontop")
UUID = "f81673cb-c2d0-11f1-a7b7-2ceafc278d1d"
META, FACT = "ecp_be10_meta", "ecp_be10_facts"
ACCOUNTS = ("ecp_be10_runtime", "ecp_be10_ontop_ro", "ecp_be10_readback")
DDL = (
    ("scripts/migrations/c2/001_create_c2_runtime.sql",
     "eb50657ecd998571e9ece1a0f946a600b2fbd2f0ff4cd0df7ce3bb2d8aada057"),
    ("scripts/poc/be10/fixture.sql",
     "94c6fee85cb93750ee839a1c003d3ed8fd04350fb04fe2171d5d6dc8f1b7af89"),
)
CHILD_ENV = ("PATH", "WINDIR", "SystemRoot", "TEMP", "TMP", "ComSpec", "USERPROFILE",
             "SystemDrive", "ProgramFiles", "ProgramData", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")


def connect(user, password, database=None):
    return mysql.connector.connect(host="127.0.0.1", port=3306, user=user, password=password,
                                   database=database, connection_timeout=5, read_timeout=10, write_timeout=10,
                                   allow_local_infile=False)


def require(condition, code):
    if not condition:
        raise C2Error(code)


def execute(cursor, statement, parameters=()):
    cursor.execute(statement, parameters)
    return cursor.fetchall() if cursor.with_rows else ()


def verified_sql():
    for name, checksum in DDL:
        content = (ROOT / name).read_bytes()
        require(sha256(content).hexdigest() == checksum, "DDL_DIGEST_MISMATCH")
        yield content.decode()


def preflight(cursor):
    version, uuid, _, _, _, _ = execute(
        cursor, "SELECT VERSION(), @@server_uuid, CURRENT_USER(), CURRENT_ROLE(), @@sql_mode, @@time_zone",
    )[0]
    require(version == "8.4.11" and uuid == UUID, "MYSQL_TARGET_MISMATCH")
    require(not execute(cursor,
                        "SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME IN (%s, %s)",
                        (META, FACT)), "SCHEMA_CONFLICT")
    require(not execute(cursor, "SELECT User FROM mysql.user WHERE User IN (%s, %s, %s)", ACCOUNTS),
            "ACCOUNT_CONFLICT")
    require(bool(execute(cursor, "SHOW GRANTS")), "ADMIN_GRANTS_UNVERIFIED")
    return version


def create(cursor, scripts, created, record):
    runtime, readonly, readback = ACCOUNTS
    for schema in (META, FACT):
        execute(cursor, f"CREATE DATABASE {schema}")
        record["created_schemas"].append(schema)
    execute(cursor, "USE ecp_be10_meta")
    for script in scripts:
        for command in script.split(";"):
            if command.strip():
                execute(cursor, command)
    passwords = {}
    for account in ACCOUNTS:
        row = execute(cursor, f"CREATE USER '{account}'@'127.0.0.1' IDENTIFIED BY RANDOM PASSWORD")[0]
        created.append(account)
        require(row[:2] == (account, "127.0.0.1") and isinstance(row[2], str) and bool(row[2]),
                "CREDENTIAL_GENERATION_FAILED")
        passwords[account] = row[2]
    for table in ("c2_runtime_slot", "c2_runtime_config"):
        execute(cursor, f"GRANT SELECT ON {META}.{table} TO '{runtime}'@'127.0.0.1'")
        execute(cursor, f"GRANT INSERT ON {META}.{table} TO '{runtime}'@'127.0.0.1'")
        execute(cursor, f"GRANT SELECT ON {META}.{table} TO '{readback}'@'127.0.0.1'")
    execute(cursor, f"GRANT UPDATE (asset_id, current_revision, last_revision) ON {META}.c2_runtime_slot "
                    f"TO '{runtime}'@'127.0.0.1'")
    execute(cursor, f"GRANT UPDATE (runtime_status) ON {META}.c2_runtime_config TO '{runtime}'@'127.0.0.1'")
    execute(cursor, f"GRANT SELECT ON {FACT}.orders TO '{readonly}'@'127.0.0.1'")
    execute(cursor, f"GRANT SELECT ON {FACT}.orders TO '{readback}'@'127.0.0.1'")
    return passwords


def verify_reader(passwords, record):
    runtime, readonly, readback = ACCOUNTS
    for name, schema in ((readonly, FACT), (readback, META), (runtime, META)):
        with closing(connect(name, passwords[name], schema)) as db, closing(db.cursor()) as cursor:
            grants = execute(cursor, "SHOW GRANTS")
            require(bool(grants) and all("WITH GRANT OPTION" not in line[0] and "ALL PRIVILEGES" not in line[0]
                                         for line in grants), "ISOLATED_GRANTS_UNVERIFIED")
            require(execute(cursor, "SELECT CURRENT_USER()")[0][0] == f"{name}@127.0.0.1",
                    "ISOLATED_ACCOUNT_MISMATCH")
            if name != runtime:
                facts = execute(cursor, "SELECT id, parent_id, flag, status FROM ecp_be10_facts.orders ORDER BY id")
                require(facts == [(1, 2, 1, "OPEN"), (2, 3, 0, "OPEN"), (3, 1, 1, "CLOSED"),
                                  (4, None, 9, "OPEN")], "FIXTURE_READBACK_MISMATCH")
                try:
                    execute(cursor, "UPDATE ecp_be10_facts.orders SET flag = flag WHERE 1 = 0")
                except mysql.connector.Error as exc:
                    require(exc.errno in (1142, 1143), "WRITE_DENIAL_UNVERIFIED")
                else:
                    db.rollback()
                    raise C2Error("READONLY_IDENTITY_TOO_BROAD")
    record["fixture_readback_rows"] = 4
    record["readonly_write_denial"] = True


def check_db(password, record, directory):
    env = safe_java_env()
    env.update(PYTHONPATH=str(ROOT / "backend/src"), PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1",
               PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", BE10_MYSQL_L3="1", BE10_DB_EXPECTED_UUID=UUID,
               BE10_DB_RUNTIME_PASSWORD=password)
    command = [sys.executable, "-B", "-m", "pytest", "backend/tests/integration/test_be10_c2_mysql.py",
               "-q", "-p", "no:cacheprovider", "--basetemp", str(directory / "db-test")]
    output = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=60)
    record["mysql_pytest_exit"] = output.returncode
    tally = re.search(rb"\b([0-9]+) passed\b", output.stdout)
    record["mysql_pytest_passed"] = int(tally[1]) if tally else 0
    if output.returncode != 0:
        # Use only allowlisted diagnostic fields from the test process.
        errors = re.findall(rb"mysql\.connector\.errors\.([A-Za-z]+): ([0-9]+)", output.stdout)
        record["mysql_test_connector_error"] = [[part.decode() for part in error] for error in errors]
    require(output.returncode == 0 and record["mysql_pytest_passed"] == 1, "C2_DB_TEST_FAILED")


def safe_java_env(password=None):
    env = {key: os.environ[key] for key in CHILD_ENV if key in os.environ}
    if password is not None:
        env["ONTOP_DB_PASSWORD"] = password
    return env


def java_command(java):
    log = ONTOP / "log/logback.xml"
    return [java, "-Xmx512m", "-Dfile.encoding=UTF-8", "-Dserver.address=127.0.0.1",
            f"-Dlogback.configurationFile={log}", f"-Dlogging.config={log}",
            "-cp", str(ONTOP / "lib/*") + ";" + str(ONTOP / "jdbc/*"), "it.unibz.inf.ontop.cli.Ontop"]


def listening(pid):
    netstat = subprocess.run(["netstat.exe", "-ano", "-p", "tcp"], capture_output=True, text=True,
                             errors="replace", timeout=5)
    addresses = []
    for line in netstat.stdout.splitlines():
        fields = line.split()
        if (len(fields) == 5 and fields[0] == "TCP" and fields[1].endswith(":18710")
                and fields[2] == "0.0.0.0:0" and fields[-1] == str(pid)):
            addresses.append(fields[1])
    if addresses:
        require(addresses == ["127.0.0.1:18710"], "ONTOP_LISTENER_NOT_ISOLATED")
    return bool(addresses)


def _read_log(stream, entries, failures, stage):
    for line in stream:
        if "query:all" in line and '"payload"' in line:
            try:
                payload = json.loads(line[line.index("{"):])["payload"]
                if "sparqlQuery" in payload and "reformulatedQuery" in payload and len(entries) < 32:
                    entries[payload["sparqlQuery"].strip()] = payload["reformulatedQuery"]
            except (ValueError, KeyError, TypeError):
                pass
        if re.search(r"\b(?:Exception|ERROR|Error)\b", line) and len(failures) < 16:
            tags = re.findall(r"\b([A-Z][a-zA-Z]+(?:Exception|Error))\b", line)
            failures.extend(tags[: 16 - len(failures)])
        stage[0] |= "Started OntopEndpointApplication" in line


def ontop(directory, password, record):
    observation = poc.specimen()
    config = compile_config(observation, 1)
    bundle = directory / "bundle"
    poc.prepare(bundle, config)
    java = shutil.which("java.exe")
    require(java is not None and (ONTOP / "lib/ontop-cli-5.5.0.jar").is_file()
            and (ONTOP / "jdbc/mysql-connector-j-26.10.0.jar").is_file(), "ONTOP_DISTRIBUTION_MISMATCH")
    command = java_command(java)
    component_version = subprocess.run(command + ["--version"], cwd=bundle, env=safe_java_env(),
                                       capture_output=True, timeout=20)
    require(component_version.returncode == 0 and b"5.5.0" in component_version.stdout + component_version.stderr,
            "ONTOP_VERSION_MISMATCH")
    record["ontop_version"] = "5.5.0"
    record["connector_j_version"] = "26.10.0"
    settings = (ROOT / "scripts/poc/be10/ontop.properties.example").read_text(encoding="utf-8")
    settings = settings.replace("ontop.queryLogging=false", "ontop.queryLogging=true")
    settings += "\nontop.queryLogging.includeSparqlQuery=true\nontop.queryLogging.includeReformulatedQuery=true\n"
    (bundle / "poc.properties").write_text(settings, encoding="utf-8")
    common = ["-m", "mapping.obda", "-t", "ontology.ttl", "-p", "poc.properties"]
    env = safe_java_env(password)
    validation = subprocess.run(command + ["validate"] + common, cwd=bundle, env=env, capture_output=True,
                                timeout=40)
    record["ontop_validate_exit"] = validation.returncode
    if validation.returncode != 0:
        record["ontop_validation_errors"] = sorted(set(re.findall(
            r"\b([A-Z][a-zA-Z]+(?:Exception|Error))\b",
            (validation.stdout + validation.stderr).decode(errors="replace"),
        )))[:16]
    require(validation.returncode == 0 and b"Validation completed" in validation.stdout + validation.stderr,
            "ONTOP_VALIDATION_FAILED")
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 18710))
    requests, errors, ready_message = {}, [], [False]
    process = subprocess.Popen(command + ["endpoint", "--port", "18710", "--disable-portal-page"] + common,
                               cwd=bundle, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace")
    worker = Thread(target=_read_log, args=(process.stdout, requests, errors, ready_message), daemon=True)
    worker.start()
    try:
        end = monotonic() + 25
        while not ready_message[0] or not listening(process.pid):
            require(process.poll() is None, "ONTOP_ENDPOINT_EXITED")
            require(monotonic() < end, "ONTOP_ENDPOINT_START_TIMEOUT")
            sleep(0.4)
        record["ontop_endpoint_loopback"] = True
        result = io.StringIO()
        with redirect_stdout(result):
            poc.probe(bundle, config, observation.connection, config.ref.digest, "5.5.0", "be10-loopback-18710")
        record["ontop_probe"] = json.loads(result.getvalue())
        end = monotonic() + 5
        queries = tuple(poc.compiled_cases(config))
        while any(query.sparql not in requests for _, query, _, _ in queries) and monotonic() < end:
            sleep(0.1)
        record["query_reformulation"] = {
            name: _synthetic_sql(requests[query.sparql]) for name, query, _, _ in queries if query.sparql in requests
        }
        (bundle / "invalid.obda").write_text("invalid synthetic mapping", encoding="utf-8")
        rejected = subprocess.run(command + ["validate", "-m", "invalid.obda", *common[2:]],
                                  cwd=bundle, env=env, capture_output=True, timeout=35)
        output = rejected.stdout + rejected.stderr
        record["ontop_bad_candidate_exit"] = rejected.returncode
        require(b"Validation completed" not in output, "BROKEN_CANDIDATE_ACCEPTED")
        with redirect_stdout(io.StringIO()):
            poc.probe(bundle, config, observation.connection, config.ref.digest, "5.5.0", "be10-loopback-18710")
        record["good_endpoint_after_bad_candidate"] = True
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)
        worker.join(timeout=5)
        process.stdout.close()
        record["ontop_endpoint_stopped"] = process.poll() is not None
        record["ontop_endpoint_error_classes"] = sorted(set(errors))


def _synthetic_sql(reformulated):
    # Persist only the selected SQL from the fixed fixture queries.
    sql = re.split(r"\bSELECT\b", reformulated, maxsplit=1, flags=re.IGNORECASE)
    require(len(sql) == 2 and "orders" in sql[1].lower(), "ONTOP_SQL_EVIDENCE_UNEXPECTED")
    return ("SELECT" + sql[1]).strip()[:4000]


def session(directory):
    scripts = tuple(verified_sql())
    report_path = directory / "result.json"
    record = {"status": "WAITING_FOR_MASKED_CREDENTIAL", "created_schemas": [], "locked_accounts": []}

    def save():
        report_path.write_text(json.dumps(record, indent=2), encoding="utf-8")

    save()
    created = []
    try:
        user = input("BE-10 isolated MySQL administrator account (Enter for root): ").strip() or "root"
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Administrator password (hidden locally): ")
        require(bool(password), "CREDENTIAL_NOT_PROVIDED")
        record["status"] = "DB_PREFLIGHT"
        save()
        with closing(connect(user, password)) as admin, closing(admin.cursor()) as cursor:
            password = None
            try:
                record["mysql_version"] = preflight(cursor)
                record["status"] = "CREATE_ISOLATED_OBJECTS"
                save()
                passwords = create(cursor, scripts, created, record)
                admin.commit()
                verify_reader(passwords, record)
                record["status"] = "TEST_MYSQL"
                save()
                check_db(passwords[ACCOUNTS[0]], record, directory)
                record["status"] = "TEST_ONTOP"
                save()
                ontop(directory, passwords[ACCOUNTS[1]], record)
                record["status"] = "ISOLATED_COMPONENT_COMPLETE"
            finally:
                admin.rollback()
                for account in created:
                    try:
                        execute(cursor, f"ALTER USER '{account}'@'127.0.0.1' ACCOUNT LOCK")
                        record["locked_accounts"].append(account)
                    except mysql.connector.Error:
                        record["cleanup_error"] = "ACCOUNT_LOCK_FAILED"
    except (Exception, KeyboardInterrupt) as exc:
        record["failure_stage"] = record["status"]
        record["status"] = "FAILED_OR_BLOCKED"
        record["error"] = exc.code if isinstance(exc, C2Error) else type(exc).__name__
        if isinstance(exc, mysql.connector.Error):
            record["mysql_errno"] = exc.errno
    save()
    print(record["status"] + ". Non-secret receipt: " + str(report_path), flush=True)
    return 0 if record["status"] == "ISOLATED_COMPONENT_COMPLETE" and not record.get("cleanup_error") else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--approved-isolated-run", action="store_true", required=True)
    args = parser.parse_args()
    args.directory.mkdir()
    raise SystemExit(session(args.directory))


if __name__ == "__main__":
    main()
