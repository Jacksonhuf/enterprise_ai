from pathlib import Path
from unittest.mock import Mock

from mysql.connector import Error
from pydantic import ValidationError
import pytest

from backend.tests.unit.test_a5_mapping import EVIDENCE, ROOT, fixture
from cognitive_platform.domains.a_assets.a5_model import A5Error, Candidate
from cognitive_platform.domains.a_assets.a5_mysql import MySQLRepository


def test_wire_shape_is_immutable_and_rejects_sql():
    service, _, _, _, _, candidates = fixture()
    base = candidates["A"]
    snapshot = service.create(EVIDENCE, "serialization", base)
    assert type(snapshot).model_validate_json(snapshot.model_dump_json()) == snapshot
    with pytest.raises(ValidationError):
        Candidate.model_validate({**base.model_dump(), "sql": "SELECT 1"})
    with pytest.raises(ValidationError):
        base.name = "changed"


def test_mysql_uses_parameterized_compare_and_swap_and_rolls_back_on_error():
    service, _, _, _, _, candidates = fixture()
    first = service.create(EVIDENCE, "mysql-fixture", candidates["A"])
    second = service.revise(EVIDENCE, "mysql-fixture", candidates["A"], expected_revision=1)
    cursor, connection = Mock(), Mock()
    connection.cursor.return_value = cursor
    repository = MySQLRepository(lambda: connection)
    cursor.rowcount = 1
    cursor.execute.side_effect = [None, Error("private driver message", errno=1062)]
    with pytest.raises(A5Error, match="ALREADY_EXISTS") as failure:
        with repository.transaction() as store:
            store.append(second, 1)
    assert failure.value.__context__ is None
    statement, bindings = cursor.execute.call_args_list[0].args
    assert "WHERE mapping_id = %s AND current_revision = %s" in statement
    assert bindings == (2, b"mysql-fixture", 1)
    connection.rollback.assert_called_once()
    connection.commit.assert_not_called()
    connection.close.assert_called_once()
    cursor.reset_mock(side_effect=True)
    cursor.rowcount = 0
    with pytest.raises(A5Error, match="WRITE_CONFLICT"):
        with repository.transaction() as store:
            store.append(second, 1)
    cursor.execute.assert_called_once()
    cursor.reset_mock()
    cursor.fetchone.return_value = (1, first.model_dump_json())
    with repository.transaction(readonly=True) as store:
        assert store.get(first.mapping_id, revision=1) == first
    assert connection.start_transaction.call_args.kwargs["readonly"] is True
    connection.commit.assert_called_once()


def test_explicit_ddl_is_a5_only():
    migration = Path(ROOT, "scripts/migrations/a5/001_create_a5_mapping.sql").read_text(encoding="utf-8")
    statements = migration.strip().rstrip(";").split(";")
    assert [statement.split()[2] for statement in statements] == ["a5_mapping", "a5_mapping_revision"]
    assert all(statement.strip().startswith("CREATE TABLE a5_") for statement in statements)
