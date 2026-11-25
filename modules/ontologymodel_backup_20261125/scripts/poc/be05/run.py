"""Explicit G2-ONTOP harness; importing this module never connects or starts a process."""

from contextlib import closing
import csv
from hashlib import sha256
import io
from os.path import relpath
from pathlib import Path
import re
import subprocess

from mysql.connector import Error, connect as mysql_connect

from .derive import GROUPS, PocError, derive, select_source, write_bundle


EXPECTED = {
    "A": dict(orders=4, workOrders=4, operations=12, triggers=4, contains=12, dependencies=8,
              precedenceEdges=8, directed=8, reversed=0, dates=4, decimals=4, timestamps=4, booleans=12, nonNullScrap=0),
    "B": dict(inventory=9, completeQuantities=9, commitments=2, inbound=2, shifts=0, maintenance=0),
}
ROWS = {"A": dict(customer_orders=4, production_orders=4, operations=12, operation_dependencies=8),
        "B": dict(inventory=9, atp_commitments=2, inventory_inbound=2, purchase_orders=2, work_center_calendar=70,
                  work_center_shifts=0, work_center_maintenance_schedule=0)}


def verify_grants(grants, group):
    database, tables = GROUPS[group]
    granted = set()
    for grant in grants:
        if "WITH GRANT OPTION" in grant:
            raise PocError("JDBC_ACCOUNT_NOT_READ_ONLY")
        if grant.startswith("GRANT USAGE ON *.* TO "):
            continue
        match = re.fullmatch(rf"GRANT SELECT ON `{database}`\.`([a-z_]+)` TO .+", grant)
        if match is None or match[1] not in tables:
            raise PocError("JDBC_ACCOUNT_NOT_READ_ONLY")
        granted.add(match[1])
    if granted != tables:
        raise PocError("JDBC_ACCOUNT_MISSING_READ_GRANTS")


def verify_result(group, text):
    reader = csv.DictReader(io.StringIO(text))
    expected = EXPECTED[group]
    if reader.fieldnames != list(expected):
        raise PocError("QUERY_FIELDS_MISMATCH")
    row = next(reader, None)
    if row is None:
        raise PocError("QUERY_NO_RESULT")
    if next(reader, None) is not None or None in row or any(
            value is None or not re.fullmatch(r"[0-9]{1,9}", value) for value in row.values()):
        raise PocError("QUERY_RESULT_SHAPE_MISMATCH")
    actual = {key: int(value) for key, value in row.items()}
    if actual != expected:
        raise PocError("QUERY_RESULT_MISMATCH", actual)
    return actual


def preflight(bundle, connect):
    database = GROUPS[bundle.group][0]
    counts = {}
    try:
        with closing(connect()) as connection:
            connection.start_transaction(readonly=True, isolation_level="REPEATABLE READ")
            try:
                with closing(connection.cursor()) as cursor:
                    cursor.execute("SELECT DATABASE(), VERSION()")
                    selected, version = cursor.fetchone()
                    if selected != database:
                        raise PocError("ADMISSION_WRONG_DATABASE")
                    cursor.execute("SHOW GRANTS")
                    verify_grants((row[0] for row in cursor.fetchall()), bundle.group)
                    checks = [(f"rows:{table}", f"SELECT COUNT(*) FROM {select_source(database, table, 'src')}", expected)
                              for table, expected in ROWS[bundle.group].items()]
                    for label, statement, expected in (*checks, *bundle.checks):
                        cursor.execute(statement)
                        actual = cursor.fetchone()[0]
                        if actual != expected:
                            raise PocError("ADMISSION_MISMATCH", label, expected, actual)
                        counts[label] = actual
            finally:
                connection.rollback()
    except Error:
        raise PocError("ADMISSION_MYSQL_FAILED") from None
    return version, counts


def cli(*args, cwd=None):
    try:
        result = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise PocError("ONTOP_START_OR_TIMEOUT", args[1]) from None
    output = (result.stdout + b"\n" + result.stderr).decode("utf-8", errors="replace")
    if result.returncode or re.search(r"(^|\s)ERROR\b|Exception in thread|^\s+at [\w.$]+\(", output, re.MULTILINE):
        code = ("ONTOP_JDBC_FAILURE" if re.search(r"(?i)SQLException|Access denied|jdbc driver|Communications link failure", output)
                else "ONTOP_COMPONENT_FAILURE")
        raise PocError(code, args[1], result.returncode)
    return output


def cli_path(path, directory):
    try:
        return Path(relpath(path, directory)).as_posix()
    except ValueError:
        raise PocError("CLI_FILES_MUST_SHARE_VOLUME") from None


def run_group(service, evidence, mapping_id, revision, group, *, ontop, properties, directory):
    bundle = derive(service, evidence, mapping_id, revision, group)
    workspace = Path(__file__).resolve().parents[3]
    ontop, properties, directory = (Path(value).resolve() for value in (ontop, properties, directory))
    query = Path(__file__).with_name(f"{group}.rq").resolve()
    if properties.is_relative_to(workspace) or directory.is_relative_to(workspace):
        raise PocError("USE_APPROVED_NON_REPO_PATHS")
    for path in (ontop, properties, directory, query):
        if not re.fullmatch(r"[A-Za-z0-9_./:\\ -]+", str(path)):
            raise PocError("UNSAFE_CLI_PATH")
    profile_arg = cli_path(properties, directory)
    query_arg = cli_path(query, directory)
    profile = {}
    for line in properties.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if (not separator or key not in ("jdbc.url", "jdbc.driver", "jdbc.user", "jdbc.password") or key in profile
                or not re.fullmatch(r"[!-\[\]-~]+", value)):
            raise PocError("INVALID_JDBC_PROFILE")
        profile[key] = value
    database = GROUPS[group][0]
    expected_url = f"jdbc:mysql://127.0.0.1:3306/{database}?useCursorFetch=true"
    if (len(profile) != 4 or profile.get("jdbc.url") != expected_url
            or profile.get("jdbc.driver") != "com.mysql.cj.jdbc.Driver"):
        raise PocError("POC_JDBC_TARGET_MISMATCH")

    def approved_connection():
        return mysql_connect(host="127.0.0.1", port=3306, database=database, connection_timeout=5,
                             user=profile["jdbc.user"], password=profile["jdbc.password"])

    mysql_version, counts = preflight(bundle, approved_connection)
    version = cli(str(ontop), "--version")
    if not re.search(r"\b5\.5\.0\b", version):
        raise PocError("ONTOP_VERSION_MISMATCH")
    write_bundle(bundle, directory)
    common = ("-m", "mapping.obda", "-t", "ontology.ttl", "-p", profile_arg)
    validation = cli(str(ontop), "validate", *common, cwd=directory)
    if "Validation completed" not in validation:
        raise PocError("ONTOP_VALIDATION_UNCONFIRMED")
    output = directory / "result.csv"
    cli(str(ontop), "query", *common, "-q", query_arg, "-o", output.name, cwd=directory)
    if not output.is_file():
        raise PocError("QUERY_NO_OUTPUT")
    result = verify_result(group, output.read_text(encoding="utf-8-sig"))
    return {**bundle.evidence, "ontop_version": "5.5.0", "mysql_version": mysql_version, "admission": counts,
            "query_sha256": sha256(query.read_bytes()).hexdigest(), "expected": EXPECTED[group], "actual": result}
