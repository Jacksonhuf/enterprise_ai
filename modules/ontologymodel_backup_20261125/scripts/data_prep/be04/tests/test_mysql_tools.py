from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest

from scripts.data_prep.be04 import mysql_copy, mysql_plan as plan, verify_mysql


def test_fixed_allowlist_schema_hashes_and_bound_columns():
    tables = plan.load_plan()
    statements = Path(plan.__file__).with_name("mysql_target_schema.sql").read_text(encoding="utf-8").strip().split("\n\n")
    assert len(tables) == 7
    assert tuple(table.name for table in tables) == tuple(plan.KEYS)
    assert "\nCREATE DATABASE " in statements[0]
    for table, statement in zip(tables, statements[1:], strict=True):
        normalized = statement.strip().removesuffix(";").replace(plan.quoted(plan.TARGET) + ".", "", 1)
        assert sha256(normalized.encode()).hexdigest() == table.target_ddl
        assert f"PRIMARY KEY ({plan.quoted(table.key)})" in normalized
        assert all(f"  {plan.quoted(column)} " in normalized for column in table.columns)


def test_row_digest_changes_when_only_nonkey_data_changes():
    table = plan.Table("inventory", "inventory_id", ("inventory_id", "amount", "work_date"),
                       "", "", frozenset({"work_date"}))
    first = plan.fingerprint(table, [[("key", Decimal("1.5000"), "2026-11-20")]])
    second = plan.fingerprint(table, [[("key", Decimal("1.5000"), None)]])
    assert first.count == second.count == 1
    assert first.keys_sha256 == second.keys_sha256
    assert first.data_sha256 != second.data_sha256


@pytest.mark.parametrize("values", [["dup", "dup"], [""], [" trim"], [None]])
def test_invalid_candidate_keys_block_copy(values):
    table = plan.load_plan()[0]
    rows = [(value,) + (None,) * (len(table.columns)-1) for value in values]
    with pytest.raises(plan.PlanError, match="INVALID_BUSINESS_KEY"):
        plan.fingerprint(table, [rows])


class Target:
    def __init__(self):
        self.state = "empty"
        self.transactions = []
        self.commits = 0
        self.rollbacks = 0

    def start_transaction(self, **options):
        self.transactions.append(options)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


@pytest.fixture
def harness(monkeypatch):
    source, target = object(), Target()
    roles = []
    locks = []
    transfers = []
    snapshots = {
        state: {name: plan.Snapshot(count, state, state) for name in plan.KEYS}
        for state, count in (("empty", 0), ("loaded", 1), ("partial", 2))
    }

    @contextmanager
    def connect(role):
        roles.append(role)
        yield source if role == "SOURCE" else target

    def transfer(source_connection, target_connection, tables):
        assert source_connection is source and target_connection is target
        transfers.append(tuple(table.name for table in tables))
        target.state = "loaded"

    monkeypatch.setattr(plan, "connect", connect)
    monkeypatch.setattr(plan, "target_reader_configured", lambda: True)
    monkeypatch.setattr(plan, "inspect_source", lambda connection, tables: ("source", "8.4.11", "instance", snapshots["loaded"]))
    monkeypatch.setattr(plan, "connection_facts", lambda connection, database: ("target", "8.4.11", "instance"))
    monkeypatch.setattr(plan, "confirm_schema", lambda *args: None)
    monkeypatch.setattr(plan, "lock_target", lambda connection: locks.append(connection))
    monkeypatch.setattr(plan, "snapshot", lambda connection, database, tables, lock=False: snapshots[connection.state])
    monkeypatch.setattr(plan, "transfer", transfer)
    return target, roles, locks, transfers


def test_default_uses_reader_and_does_not_write(harness, capsys):
    target, roles, locks, transfers = harness
    assert mysql_copy.main([]) == 0
    assert roles == ["SOURCE", "TARGET_READ"]
    assert target.transactions[0]["readonly"] is True
    assert not locks and not transfers and target.commits == 0
    assert '"status": "empty"' in capsys.readouterr().out


def test_copy_is_idempotent_and_verifier_uses_reader(harness):
    target, roles, locks, transfers = harness
    evidence = {}
    assert mysql_copy.run(evidence, execute=True) == 0
    assert evidence["status"] == "copied"
    assert mysql_copy.run(evidence, execute=True) == 0
    assert evidence["status"] == "identical"
    assert roles == ["SOURCE", "TARGET_WRITE", "SOURCE", "TARGET_WRITE"]
    assert len(transfers) == 1 and target.commits == 1
    assert transfers[0] == tuple(plan.KEYS)
    assert locks == [target, target]
    assert verify_mysql.run(evidence) == 0
    assert roles[-1] == "TARGET_READ" and evidence["status"] == "verified"


def test_conflicting_target_stops_before_transfer(harness):
    target, _, _, transfers = harness
    target.state = "partial"
    with pytest.raises(plan.PlanError, match="TARGET_DATA_DIFFERS"):
        mysql_copy.run({}, execute=True)
    assert not transfers and target.commits == 0 and target.rollbacks == 1


def test_shared_admin_connections_require_opt_in(harness, monkeypatch):
    target, _, locks, transfers = harness
    monkeypatch.setattr(plan, "connection_facts", lambda connection, database: ("source", "8.4.11", "instance"))
    with pytest.raises(plan.PlanError, match="TARGET_CONNECTION_NOT_ISOLATED"):
        mysql_copy.run({}, execute=True)
    assert not locks and not transfers and target.commits == 0
    evidence = {}
    assert mysql_copy.run(evidence, execute=True, allow_shared_account=True) == 0
    assert evidence["shared_account"] is True and target.commits == 1
    with pytest.raises(plan.PlanError, match="TARGET_CONNECTION_NOT_ISOLATED"):
        verify_mysql.run({})
    assert verify_mysql.run({}, allow_shared_account=True) == 0


def test_mismatch_after_transfer_stops_before_commit(harness, monkeypatch):
    target, _, _, _ = harness

    def failed_copy(source, target, tables):
        target.state = "partial"

    monkeypatch.setattr(plan, "transfer", failed_copy)
    with pytest.raises(plan.PlanError, match="POST_COPY_DATA_DIFFERS"):
        mysql_copy.run({}, execute=True)
    assert target.commits == 0 and target.rollbacks == 1
