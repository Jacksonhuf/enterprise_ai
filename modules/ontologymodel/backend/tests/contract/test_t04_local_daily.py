"""Windows-independent lifecycle tests. All proofs and identities here are fixtures."""

from contextlib import nullcontext
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.g_governance.access_control import AccessRequest
from scripts.initialization.supply_chain import local_02_daily as daily, local_02_ontop as host
from scripts.initialization.supply_chain import local_02_recovery as recovery


@pytest.fixture
def issued(monkeypatch, tmp_path):
    config = {"uuid": "instance"}
    record = {}
    monkeypatch.setattr(daily, "STORE", tmp_path)
    monkeypatch.setattr(daily, "DAILY", tmp_path / "record")
    monkeypatch.setattr(daily, "enrollment", lambda: ("user", config))
    monkeypatch.setattr(daily, "confirm", Mock())
    monkeypatch.setattr(daily, "sealed_bytes", lambda path: path.read_bytes())
    monkeypatch.setattr(daily, "read_record", lambda path: record)

    def save(path, value):
        record.update(value)
        path.write_text(value["id"])

    monkeypatch.setattr(daily, "persist", save)
    daily.issue()
    return config, record


def test_exact_issue_revoke_and_reissue(issued):
    config, record = issued
    auth = daily.DailyAuthority("user", config)
    assert auth.expiry - datetime.fromisoformat(record["issued"]) == timedelta(days=30)
    assert auth.authenticate(auth.evidence)
    with pytest.raises(ValueError):
        daily.issue()
    daily.revoked_path(record).touch()
    assert not auth.authenticate(auth.evidence)
    with pytest.raises(ValueError):
        daily.DailyAuthority("user", config)
    daily.issue()
    renewed = daily.DailyAuthority("user", config)
    assert renewed.grant_id != auth.grant_id and not auth.authenticate(auth.evidence)
    assert daily.confirm.call_count == 2


@pytest.mark.parametrize("change", ["expired", "future", "duration", "instance", "subject", "scope", "revoked"])
def test_invalid_grant(issued, change):
    config, record = issued
    if change in ("expired", "future", "duration"):
        start = daily.now() + timedelta(days={"expired": -31, "future": 1, "duration": -1}[change])
        record.update(issued=start.isoformat(), expires=(start + timedelta(days=31 if change == "duration" else 30)).isoformat())
    if change == "instance":
        config["uuid"] = "wrong"
    if change == "scope":
        record["scope"]["actions"].append("c2.activate")
    if change == "revoked":
        (daily.STORE / "revoked").touch()
    with pytest.raises(ValueError):
        daily.DailyAuthority("other" if change == "subject" else "user", config)


def test_live_record_replacement(issued):
    auth = daily.DailyAuthority("user", issued[0])
    daily.DAILY.write_text("replacement")
    assert not auth.authenticate(auth.evidence)


@pytest.mark.parametrize("action", sorted(daily.SHORT))
def test_short_permissions_are_separate_and_cleared_on_error(issued, action):
    auth = daily.DailyAuthority("user", issued[0])
    request = AccessRequest(action, "resource", frozenset(("scope",)))
    auth.allow(action, "resource", "scope")
    assert auth.grant(auth.user, request) is None
    with pytest.raises(ValueError):
        with auth.temporary((action,), daily.now() + timedelta(minutes=31)):
            pytest.fail("long approval")
    with pytest.raises(RuntimeError):
        with auth.temporary((action,), daily.now() + timedelta(minutes=5)):
            if action.startswith(("a5.", "c1.")):
                assert auth.grant(auth.user, request) is None
                auth.graph = lambda: True
            assert all(auth.grant(p, request) for p in auth.policy)
            raise RuntimeError()
    assert not auth.extra and auth.deadline is None
    assert all((action, "resource") not in rights for rights in auth.policy.values())


def test_deployment_artifacts_cannot_reuse_old_session():
    config = Mock()
    config.ref.key.mapping_id = daily.ap3.TARGET
    config.ref.revision = 1
    assert host.artifact(host.SESSION, config) == host.SESSION
    config.ref.revision = 2
    assert host.artifact(host.SESSION, config).name == "05f-r2-session.dpapi"
    assert host.artifact(host.STOP, config).name == "05f-r2-stop"


def test_shift_catalog_only_accepts_approved_graph_id(monkeypatch):
    a5 = daily.ap3
    local = Mock()
    ids = [a5.GRAPH_TARGET, a5.RESULT_TARGET]
    catalog = Mock(return_value=ids)
    monkeypatch.setattr(a5, "catalog_ids", catalog)
    local.reader.list.return_value = ()
    local.reader.get.side_effect = a5.A5Error("NOT_FOUND")
    local.reader.get_formal_revision.return_value = None
    assert a5.LocalMapping.inspect(local) == (None, None)
    catalog.assert_called_once_with(local.connections, verification=False)
    local.reader.list.assert_called_once_with(local.evidence, (a5.TARGET,))
    assert a5.LocalMapping.inspect(local, verification=True) == (None, None)
    catalog.assert_called_with(local.connections, verification=True)
    ids.append("unknown")
    with pytest.raises(ValueError, match="Additional catalog"):
        a5.LocalMapping.inspect(local)


@pytest.mark.parametrize("mode, live, stop", [("inspect", False, False), ("inspect", True, False),
                                               ("verify", False, False), ("verify", True, True),
                                               ("verify", True, False)])
def test_inspection_never_queries_and_verify_checks_listener(monkeypatch, tmp_path, mode, live, stop):
    config = Mock()
    config.ref.key.mapping_id = daily.ap3.TARGET
    config.ref.revision = 1
    deps, db, row = Mock(), Mock(), Mock()
    marker = tmp_path / "stop"
    if stop:
        marker.touch()
    monkeypatch.setattr(daily, "serialized", nullcontext)
    monkeypatch.setattr(recovery.rt, "upstream", lambda setup: (deps, config))
    monkeypatch.setattr(recovery.rt, "connect_runtime", lambda instance: db)
    monkeypatch.setattr(recovery, "current", lambda *args: (None, None, config, row))
    monkeypatch.setattr(recovery, "running", lambda session: session is row and live)
    monkeypatch.setattr(host, "STOP", marker)
    control = Mock()
    monkeypatch.setattr(recovery.rt, "control", control)
    if mode == "verify" and (not live or stop):
        with pytest.raises(ValueError, match="offline deployment"):
            recovery.read_current(mode)
    else:
        recovery.read_current(mode)
    if mode == "verify" and live and not stop:
        control.assert_called_once_with("verify", deps, db, config, None)
    else:
        control.assert_not_called()
