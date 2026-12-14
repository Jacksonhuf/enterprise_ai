from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

from mysql.connector import Error
from pydantic import ValidationError
import pytest

from backend.tests.contract.test_t04_a5_publish_gate import publication_fixture
from backend.tests.unit.test_a5_mapping import APP, EVIDENCE, ROOT, fixture
from cognitive_platform.domains.a_assets.a5_model import A5Error, Candidate, FormalRevision
from cognitive_platform.domains.a_assets.a5_mysql import MySQLRepository
from cognitive_platform.shared.errors import AuthorizationDenied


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


def test_formal_release_is_independent_of_saved_revisions():
    setup = publication_fixture()
    service, candidates = setup.a5, setup.candidates
    mapping_id = "formal-fixture"
    base = service.create(EVIDENCE, mapping_id, candidates["A"])
    assert service.get_formal_revision(EVIDENCE, mapping_id) is None
    with pytest.raises(A5Error, match="^FORMAL_REVISION_NOT_FOUND$"):
        service.get_effective_revision(EVIDENCE, mapping_id)

    first = service.publish(EVIDENCE, mapping_id, 1, expected_generation=0)
    draft = service.revise(EVIDENCE, mapping_id, candidates["A"], expected_revision=1)
    assert service.get(EVIDENCE, mapping_id) == draft
    assert service.get(EVIDENCE, mapping_id, revision=1) == base
    assert service.get_effective_revision(EVIDENCE, mapping_id) == first
    with pytest.raises(A5Error, match="^WRITE_CONFLICT$"):
        service.publish(EVIDENCE, mapping_id, 2, expected_generation=0)

    revoked = service.revoke(EVIDENCE, mapping_id, expected_generation=first.generation)
    assert revoked.status == "REVOKED" and revoked.generation == 2
    assert service.get_formal_revision(EVIDENCE, mapping_id) == revoked
    with pytest.raises(A5Error, match="^FORMAL_REVISION_REVOKED$"):
        service.get_effective_revision(EVIDENCE, mapping_id)
    restored = service.publish(EVIDENCE, mapping_id, 1, expected_generation=revoked.generation)
    assert restored.revision == first.revision and restored.approval_ref != first.approval_ref
    assert service.get(EVIDENCE, mapping_id) == draft


def test_formal_actions_require_scope_and_publish_revalidates_exact_dependencies():
    setup = publication_fixture()
    service, c1, policy, candidates = setup.a5, setup.c1, setup.policy, setup.candidates
    mapping_id = "formal-scopes"
    first = service.create(EVIDENCE, mapping_id, candidates["A"])
    resource = first.candidate.resources[0]
    resource_scope = f"c1/resource/{resource.resource_id}"
    policy.denied.add((APP, "a5.publish", resource_scope))
    with pytest.raises(AuthorizationDenied):
        service.publish(EVIDENCE, mapping_id, 1, expected_generation=0)
    policy.denied.clear()
    c1.resources[resource.resource_id]["revision"] = 2
    with pytest.raises(A5Error, match="^C1_VERSION_MISMATCH$"):
        service.publish(EVIDENCE, mapping_id, 1, expected_generation=0)
    assert service.get_formal_revision(EVIDENCE, mapping_id) is None
    c1.resources[resource.resource_id]["revision"] = resource.revision
    service.publish(EVIDENCE, mapping_id, 1, expected_generation=0)

    policy.denied.add((APP, "a5.revoke", resource_scope))
    with pytest.raises(AuthorizationDenied):
        service.revoke(EVIDENCE, mapping_id, expected_generation=1)
    policy.denied.add((APP, "a5.read", resource_scope))
    with pytest.raises(AuthorizationDenied):
        service.get_effective_revision(EVIDENCE, mapping_id)


def test_concurrent_publications_compete_on_the_formal_generation(monkeypatch):
    setup = publication_fixture()
    store, service, candidates = setup.store, setup.a5, setup.candidates
    mapping_id = "formal-race"
    service.create(EVIDENCE, mapping_id, candidates["A"])
    service.publish(EVIDENCE, mapping_id, 1, expected_generation=0)
    service.revise(EVIDENCE, mapping_id, candidates["A"], expected_revision=1)
    service.revise(EVIDENCE, mapping_id, candidates["A"], expected_revision=2)
    before_write = Barrier(2)
    save = store.set_formal_revision

    def race(release, generation):
        before_write.wait(timeout=10)
        save(release, generation)

    monkeypatch.setattr(store, "set_formal_revision", race)

    def publish(revision):
        try:
            return service.publish(EVIDENCE, mapping_id, revision, expected_generation=1)
        except A5Error as failure:
            return failure.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(workers.map(publish, (2, 3)))
    current = service.get_effective_revision(EVIDENCE, mapping_id)
    assert current.generation == 2 and current.revision in (2, 3)
    assert outcomes.count("WRITE_CONFLICT") == 1
    assert outcomes.count(current) == 1
    assert service.get(EVIDENCE, mapping_id).revision == 3


def test_formal_mysql_compare_and_swap_uses_separate_table_and_redacts_read_errors():
    cursor, connection = Mock(), Mock()
    connection.cursor.return_value = cursor
    repository = MySQLRepository(lambda: connection)
    first = FormalRevision(mapping_id="formal-sql", revision=1, generation=1, status="PUBLISHED")
    revoked = first.model_copy(update={"generation": 2, "status": "REVOKED"})
    with repository.transaction() as store:
        store.set_formal_revision(first, 0)
    insert, values = cursor.execute.call_args.args
    assert "INSERT INTO a5_mapping_formal" in insert
    assert values == (1, 1, "PUBLISHED", b"formal-sql")

    cursor.execute.side_effect = Error("driver message", errno=1062)
    with pytest.raises(A5Error, match="^WRITE_CONFLICT$"):
        with repository.transaction() as store:
            store.set_formal_revision(first, 0)
    cursor.execute.side_effect = None
    cursor.rowcount = 0
    with pytest.raises(A5Error, match="^WRITE_CONFLICT$"):
        with repository.transaction() as store:
            store.set_formal_revision(revoked, 1)
    statement, values = cursor.execute.call_args.args
    assert "WHERE mapping_id = %s AND generation = %s" in statement
    assert values == (1, 2, "REVOKED", b"formal-sql", 1)
    assert connection.rollback.call_count == 2

    cursor.fetchone.return_value = (1, 2, "REVOKED")
    with repository.transaction(readonly=True) as store:
        assert store.get_formal_revision("formal-sql") == revoked
    cursor.execute.side_effect = Error("driver message", errno=1146)
    with pytest.raises(A5Error, match="^STORAGE_ERROR$") as failure:
        with repository.transaction(readonly=True) as store:
            store.get_formal_revision("formal-sql")
    assert failure.value.__context__ is None
    migration = Path(ROOT, "scripts/migrations/a5/002_add_a5_release.sql").read_text(encoding="utf-8")
    assert migration.startswith("CREATE TABLE a5_mapping_formal")
    assert "REFERENCES a5_mapping_revision (mapping_id, revision)" in migration
    assert "INSERT" not in migration and "UPDATE" not in migration
