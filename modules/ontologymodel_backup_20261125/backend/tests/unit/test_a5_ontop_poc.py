from contextlib import closing
from hashlib import sha256
import sqlite3
from types import SimpleNamespace

from mysql.connector import Error
import pytest
from rdflib.plugins.sparql.parser import parseQuery

from backend.tests.unit.test_a5_mapping import EVIDENCE, ROOT, fixture
from scripts.poc.be05.derive import GROUPS, PocError, TTL_HASH, derive, write_bundle
from scripts.poc.be05.run import EXPECTED, ROWS, cli, cli_path, preflight, verify_grants, verify_result


@pytest.fixture(scope="module")
def bundles():
    service, _, _, _, _, candidates = fixture()
    result = {}
    for group, proposal in candidates.items():
        saved = service.create(EVIDENCE, f"poc-fixture-{group}", proposal)
        result[group] = derive(service, EVIDENCE, saved.mapping_id, saved.revision, group)
    return result


@pytest.mark.parametrize("group", ["A", "B"])
def test_fixed_queries_and_receipts(group, bundles, tmp_path):
    bundle = bundles[group]
    directory = tmp_path / group
    write_bundle(bundle, directory)
    with pytest.raises(FileExistsError):
        write_bundle(bundle, directory)
    assert sha256((directory / "ontology.ttl").read_bytes()).hexdigest() == TTL_HASH
    assert sha256((directory / "mapping.obda").read_bytes()).hexdigest() == bundle.evidence["obda_sha256"]
    assert GROUPS["B" if group == "A" else "A"][0] not in bundle.obda
    assert bundle.obda.startswith("[PrefixDeclaration]\n") and bundle.obda.endswith("\n]]\n")
    assert parseQuery((ROOT / f"scripts/poc/be05/{group}.rq").read_text(encoding="utf-8"))
    if group == "B":
        assert "source_type` = 'PO'" in bundle.obda
        assert "PurchaseOrder" not in bundle.obda and "in_transit_details" not in bundle.obda


def test_projection_preserves_keys_direction_and_typed_nullable_values(bundles):
    statements = {section.splitlines()[0].split()[-1]: section.split("source\t\t")[1].splitlines()[0]
                  for section in bundles["A"].obda.split("\n\n") if "source\t\t" in section}
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("ATTACH DATABASE ':memory:' AS ontology_demo_database")
        connection.executescript("""
            CREATE TABLE ontology_demo_database.operations(op_id TEXT, parallel_flag INTEGER);
            CREATE TABLE ontology_demo_database.operation_dependencies(id TEXT, predecessor_op_id TEXT, op_id TEXT);
            CREATE TABLE ontology_demo_database.production_orders(wo_id TEXT, planned_start TEXT, planned_quantity TEXT,
                                                                scrap_quantity TEXT);
            CREATE TABLE ontology_demo_database.customer_orders(order_id TEXT, requested_date TEXT);
        """)
        original, later = "工序/A%20", "工序/a%20"
        connection.executemany("INSERT INTO ontology_demo_database.operations VALUES (?,?)",
                               ((original, 1), (later, 0), ("invalid-bool", 9)))
        connection.execute("INSERT INTO ontology_demo_database.operation_dependencies VALUES (?,?,?)", ("dep", original, later))
        connection.execute("INSERT INTO ontology_demo_database.production_orders VALUES (?,?,?,?)",
                           ("wo", "2026-04-03 08:00:00", "0.1200", None))
        connection.execute("INSERT INTO ontology_demo_database.customer_orders VALUES (?,?)", ("ord", "2026-04-03"))
        assert connection.execute(statements["precedes"]).fetchall() == [(original, later)]
        assert connection.execute(statements["operation.parallel_flag"]).fetchall() == [(original, "true"), (later, "false")]
        assert connection.execute(statements["production-order.scrap_quantity"]).fetchall() == []
        assert connection.execute(statements["production-order.planned_quantity"]).fetchall() == [("wo", "0.1200")]
        assert connection.execute(statements["production-order.planned_start"]).fetchall() == [("wo", "2026-04-03 08:00:00")]
        assert connection.execute(statements["customer-order.requested_date"]).fetchall() == [("ord", "2026-04-03")]
    for datatype in ("boolean", "date", "dateTime", "decimal"):
        assert f"^^xsd:{datatype}" in bundles["A"].obda


@pytest.mark.parametrize(("case", "code"), [("fields", "QUERY_FIELDS_MISMATCH"), ("empty", "QUERY_NO_RESULT"),
                                               ("wrong", "QUERY_RESULT_MISMATCH")])
def test_csv_failure_modes(case, code):
    expected = EXPECTED["B"]
    fields = ",".join(expected) if case != "fields" else "unknown"
    csv = fields + "\n" + ("0,9,2,2,0,0\n" if case == "wrong" else "")
    with pytest.raises(PocError, match=code):
        verify_result("B", csv)
    assert verify_result("B", ",".join(expected) + "\n9,9,2,2,0,0\n") == expected


@pytest.mark.parametrize(("stderr", "status", "code"), [(b"ERROR mapping was not parsed", 1, "ONTOP_COMPONENT_FAILURE"),
                                                         (b"SQLException: Access denied", 1, "ONTOP_JDBC_FAILURE"),
                                                         (b"SQLException\n\tat ontop.query(Main.java:1)", 0, "ONTOP_JDBC_FAILURE")])
def test_cli_errors_are_classified_without_leaking_output(monkeypatch, stderr, status, code):
    def fake_command(*args, **kwargs):
        return SimpleNamespace(stdout=b"private", stderr=stderr, returncode=status)

    monkeypatch.setattr("scripts.poc.be05.run.subprocess.run", fake_command)
    with pytest.raises(PocError, match=code) as failure:
        cli("ontop", "validate")
    assert "private" not in str(failure.value)


def test_cli_uses_relative_posix_paths_and_explicit_working_directory(tmp_path, monkeypatch):
    directory = tmp_path / "bundle"
    profile = cli_path(tmp_path / "A.properties", directory)
    query = cli_path(tmp_path / "queries" / "A.rq", directory)
    assert (profile, query) == ("../A.properties", "../queries/A.rq")

    def fake_command(args, *, cwd, **options):
        assert args == ("ontop", "validate", "-p", profile)
        assert cwd == directory
        return SimpleNamespace(stdout=b"Validation completed", stderr=b"", returncode=0)

    monkeypatch.setattr("scripts.poc.be05.run.subprocess.run", fake_command)
    assert "Validation completed" in cli("ontop", "validate", "-p", profile, cwd=directory)


@pytest.mark.parametrize("target", ["customer-order:blank_key", "customer-order:duplicate_key", "triggers:subject:orphan_or_nonexact"])
def test_admission_stops_on_key_or_join_violations(bundles, target):
    bundle = bundles["A"]
    statements = {sql: (1 if name == target else expected) for name, sql, expected in bundle.checks}
    statements.update({f"SELECT COUNT(*) FROM `ontology_demo_database`.`{table}` src": expected
                       for table, expected in ROWS["A"].items()})

    class Connection:
        def start_transaction(self, **options):
            assert options["readonly"]

        def cursor(self):
            return self

        def close(self):
            pass

        def rollback(self):
            pass

        def execute(self, statement):
            if statement != "SHOW GRANTS":
                self.result = (("ontology_demo_database", "TEST_FIXTURE") if statement == "SELECT DATABASE(), VERSION()"
                               else (statements[statement],))

        def fetchone(self):
            return self.result

        def fetchall(self):
            return [(f"GRANT SELECT ON `ontology_demo_database`.`{table}` TO fixture",) for table in ROWS["A"]]

    with pytest.raises(PocError, match=target):
        preflight(bundle, Connection)


def test_mysql_admission_failure_is_sanitized(bundles):
    def denied():
        raise Error("private credentials")

    with pytest.raises(PocError, match="ADMISSION_MYSQL_FAILED"):
        preflight(bundles["A"], denied)


def test_write_or_broad_grants_cannot_admit_ontop():
    for grant in ("GRANT SELECT, INSERT ON `ontology_demo_database`.`customer_orders` TO fixture",
                  "GRANT SELECT ON `ontology_demo_database`.* TO fixture", "GRANT wider_role TO fixture"):
        with pytest.raises(PocError, match="JDBC_ACCOUNT_NOT_READ_ONLY"):
            verify_grants([grant], "A")
