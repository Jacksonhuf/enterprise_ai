"""AP-03 tests with isolated storage, grants and approval records."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.a_assets.a5_model import FormalRevision, candidate_digest
from scripts.initialization.supply_chain import local_02_mapping as mapping
from scripts.initialization.supply_chain.local_02_dev import DevelopmentAuthority


@pytest.fixture
def local(tmp_path, monkeypatch):
    authority = DevelopmentAuthority("fixture", mapping.now() + timedelta(hours=1), lambda: False)
    active = SimpleNamespace(authority=authority, instance="test")
    row = SimpleNamespace(mapping_id=mapping.TARGET, revision=3, candidate=mapping.candidate(),
                          structure_digest=mapping.STRUCTURE)
    scope = mapping.approval_scope(active, row, 0)
    issued = mapping.now() - timedelta(seconds=1)
    approval = dict(scope=scope, reference="fixture", decision="APPROVED", issued=issued.isoformat(),
                    write_until=(issued + timedelta(minutes=30)).isoformat(),
                    valid_until=(issued + timedelta(days=365)).isoformat())
    monkeypatch.setattr(mapping, "REVOKED", tmp_path / "revoked")
    monkeypatch.setattr(mapping, "APPROVAL", tmp_path / "approval")
    monkeypatch.setattr(mapping, "read_record", lambda _: approval)
    monkeypatch.setattr(mapping, "admin", Mock(side_effect=AssertionError("Unexpected SQL")))
    monkeypatch.setattr(mapping, "check_serial", Mock())
    mapping.APPROVAL.write_bytes(b"isolated")
    return active, row, approval


def test_exact_candidate_and_publication_reuse(local):
    _, row, _ = local
    assert candidate_digest(row.candidate) == mapping.CANDIDATE
    assert mapping.select_mapping([]) is None
    assert mapping.select_mapping([row]) == row
    assert mapping.release_generation(None, row) == 0
    release = FormalRevision(mapping_id=row.mapping_id, revision=row.revision, generation=1, status="PUBLISHED")
    assert mapping.release_generation(release, row) == 1
    for update in ({"revision": 1}, {"status": "REVOKED"}, {"mapping_id": "other"}):
        with pytest.raises(ValueError):
            mapping.release_generation(release.model_copy(update=update), row)


@pytest.mark.parametrize("change", ["duplicate", "structure", "template", "resource"])
def test_do_not_overwrite_conflicting_rows(local, change):
    _, row, _ = local
    if change == "structure":
        row.structure_digest = "0" * 64
    elif change == "template":
        first, second = row.candidate.items
        row.candidate = row.candidate.model_copy(update={
            "items": (first.model_copy(update={"template": "urn:other/{shift_id}"}), second),
        })
    elif change == "resource":
        row.candidate = row.candidate.model_copy(update={
            "resources": (mapping.RESOURCE.model_copy(update={"revision": 2}),),
        })
    with pytest.raises(ValueError):
        mapping.select_mapping([row, row] if change == "duplicate" else [row])


@pytest.mark.parametrize("field", [
    "candidate", "mapping_id", "revision", "generation", "structure", "native", "resource", "model", "asset",
    "review_ref", "activation_revision", "instance", "user", "application", "template", "action",
])
def test_approval_cannot_be_reused_outside_the_exact_scope(local, field):
    _, _, approval = local
    with pytest.raises(ValueError):
        mapping.verify_approval(approval, {**approval["scope"], field: "changed"}, writing=True)


def test_expired_write_window_and_revoked_proof(local, monkeypatch):
    _, _, approval = local
    scope = approval["scope"]
    assert mapping.verify_approval(approval, scope, writing=True) == "fixture"
    later = mapping.now() + timedelta(hours=1)
    monkeypatch.setattr(mapping, "now", lambda: later)
    with pytest.raises(ValueError):
        mapping.verify_approval(approval, scope, writing=True)
    assert mapping.verify_approval(approval, scope, writing=False) == "fixture"
    mapping.REVOKED.touch()
    with pytest.raises(ValueError):
        mapping.verify_approval(approval, scope, writing=False)


@pytest.mark.parametrize(("action", "tables"), [("create", mapping.TABLES[:2]), ("publish", mapping.TABLES[2:])])
def test_temporary_grants_removed_on_error(local, monkeypatch, action, tables):
    active, row, _ = local
    base = {f"GRANT SELECT ON {mapping.METADATA}.{table} TO {mapping.USER}@{mapping.HOST}"
            for table in mapping.TABLES}
    base.add(f"GRANT USAGE ON *.* TO {mapping.USER}@{mapping.HOST}")
    elevated = {line.replace("SELECT ON", "SELECT, INSERT ON") if any(f".{t} TO" in line for t in tables) else line
                for line in base}
    monkeypatch.setattr(mapping, "grants", Mock(side_effect=[base, elevated, base]))
    admin = Mock()
    monkeypatch.setattr(mapping, "admin", admin)
    connections = SimpleNamespace(config={"uuid": active.instance})
    with pytest.raises(TimeoutError):
        with mapping.temporary_access(connections, active.authority, action, row.mapping_id):
            assert all((f"a5.{action}", "a5.mapping") in grants for grants in active.authority.policy.values())
            if action == "publish":
                mapping.REVOKED.touch()
                assert active.authority.authenticate(active.authority.evidence) is None
            raise TimeoutError()
    assert all(not grants for grants in active.authority.policy.values())
    assert admin.call_count == 2 * len(tables)
    assert all("a5_publish_operation" not in call.args[0] for call in admin.call_args_list)
    assert all(call.args[0].startswith("REVOKE INSERT") for call in admin.call_args_list[len(tables):])


def test_failed_approval_never_acquires_database_write_privileges(local):
    active, row, _ = local
    runner = Mock(spec=mapping.LocalMapping)
    runner.activation = active
    mapping.REVOKED.touch()
    with pytest.raises(ValueError):
        mapping.LocalMapping.write(runner, row, None)
    mapping.admin.assert_not_called()


def test_existing_formal_pointer_cannot_be_replaced(local):
    _, row, _ = local
    runner = Mock(spec=mapping.LocalMapping)
    with pytest.raises(ValueError, match="replace"):
        mapping.LocalMapping.write(runner, row, object())
    mapping.admin.assert_not_called()


def test_default_preflight_cannot_write_or_open_confirmation(monkeypatch):
    runner = Mock()
    runner.run.return_value = {}
    monkeypatch.setattr(mapping, "setup", Mock(return_value=()))
    monkeypatch.setattr(mapping, "LocalMapping", Mock(return_value=runner))
    assert mapping.main(["--confirm-local-development"]) == 0
    runner.run.assert_called_once_with("preflight", None)
    with pytest.raises(SystemExit):
        mapping.main(["apply", "--confirm-local-development"])


def test_publication_retry_reads_existing_release_without_any_write(local, monkeypatch):
    active, row, approval = local
    active.evidence = active.authority.evidence
    release = FormalRevision(mapping_id=row.mapping_id, revision=row.revision, generation=1, status="PUBLISHED")
    monkeypatch.setattr(mapping, "check_upstream", Mock())
    runner = Mock(spec=mapping.LocalMapping)
    runner.activation, runner.authority, runner.evidence = active, active.authority, active.evidence
    runner.keys = []
    runner.inspect.return_value = row, release
    runner.reader = Mock()
    runner.reader.get_effective_revision.return_value = release
    runner.reader.derivation_input.return_value = SimpleNamespace(
        snapshot=row, members=(("fixture", b"", mapping.MEMBER),),
        relations=(SimpleNamespace(native_digest=mapping.NATIVE),),
    )
    result = mapping.LocalMapping.run(runner, "apply", "publish")
    assert result["approval"] == approval["reference"] and result["formal"]["generation"] == 1
    runner.write.assert_not_called()
    mapping.admin.assert_not_called()


def test_lost_commit_reply_reads_state_without_another_publish(local, monkeypatch):
    from contextlib import nullcontext

    active, row, _ = local
    runner = Mock(spec=mapping.LocalMapping)
    runner.activation, runner.authority, runner.evidence = active, active.authority, active.authority.evidence
    runner.connections = Mock()
    runner.inspect.return_value = row, None
    monkeypatch.setattr(mapping, "temporary_access", lambda *args: nullcontext())
    monkeypatch.setattr(mapping, "check_upstream", Mock())
    runner.service.return_value.publish.side_effect = TimeoutError()
    with pytest.raises(TimeoutError):
        mapping.LocalMapping.write(runner, row, None)
    runner.service.return_value.publish.assert_called_once()
    assert runner.inspect.call_count == 2


def test_unexpected_privileges_block_the_write(local, monkeypatch):
    active, row, _ = local
    monkeypatch.setattr(mapping, "grants", Mock(return_value={"GRANT INSERT ON other_table"}))
    with pytest.raises(ValueError, match="drifted"):
        with mapping.temporary_access(Mock(), active.authority, "create", row.mapping_id):
            pytest.fail("Privilege drift was accepted")
    mapping.admin.assert_not_called()
