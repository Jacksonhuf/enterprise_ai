"""AP-04 local ports with isolated authority, storage and deployment."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cognitive_platform.domains.c_resources.c2_model import ConfigRef
from cognitive_platform.shared.errors import AuthorizationDenied
from scripts.initialization.supply_chain import local_02_ontop as host, local_02_runtime as local
from scripts.initialization.supply_chain.local_02_dev import DevelopmentAuthority


@pytest.fixture
def ports(monkeypatch, tmp_path):
    auth = DevelopmentAuthority("isolated", local.now() + timedelta(hours=1), lambda: False)
    active = SimpleNamespace(authority=auth, evidence=auth.evidence)
    deps = SimpleNamespace(mapping=SimpleNamespace(activation=active, value=local.ap3.candidate(),
                                                   authority=auth, evidence=auth.evidence))
    config = SimpleNamespace(ref=ConfigRef(key=local.KEY, revision=1, digest="a" * 64),
                             dependencies=SimpleNamespace(source_id=local.ap3.RESOURCE.source_id))
    monkeypatch.setattr(local, "independent", lambda _: [("first", "one"), ("second", "two"), ("third", "three")])
    monkeypatch.setattr(local, "REVOKED", tmp_path / "revoked")
    monkeypatch.setattr(local, "STORE", tmp_path)
    local.allow(auth, "query", "activate", "audit")
    return local.LocalPorts(deps, config)


def test_server_selects_bounds_and_request_cannot_expand_them(ports):
    ports.select_range(True)
    request = local.request_for(ports.config.ref, "LIST", ports.template.format(shift_id="third"))
    scope = ports.resolve(ports.active.evidence, ports.context, request)
    assert scope.subjects == tuple(ports.template.format(shift_id=key) for key in ("first", "second"))
    assert scope.expires_at > local.now()
    ports.select_range(False)
    full = ports.resolve(ports.active.evidence, ports.context, request)
    assert full.scope_ref != scope.scope_ref and len(full.subjects) == 3


@pytest.mark.parametrize("fault", ["app", "user", "identity", "version", "expired", "revoked"])
def test_scope_revocation_or_mismatch(ports, fault):
    ports.select_range(True)
    ref, context = ports.config.ref, ports.context
    if fault in ("app", "user"):
        ports.auth.policy[getattr(ports.auth, fault)].pop(("c2.range", "c2.runtime"))
        with pytest.raises(AuthorizationDenied):
            ports.resolve(ports.active.evidence, context, local.request_for(ref, "LIST"))
        return
    if fault == "identity":
        context = object()
    if fault == "version":
        ref = ref.model_copy(update={"revision": 2})
    if fault == "expired":
        ports.expires = local.now()
    if fault == "revoked":
        local.REVOKED.touch()
    assert ports.resolve(ports.active.evidence, context, local.request_for(ref, "COUNT")) is None


@pytest.mark.parametrize("fault", [None, "scope", "deadline", "withdrawn", "actor", "current", "reference"])
def test_approval_has_its_own_binding_and_write_window(ports, monkeypatch, fault):
    issued = local.now() - timedelta(minutes=31 if fault == "deadline" else 1)
    ports.activation = {"actor": ports.actor, "range": "local"}
    approval = dict(scope=ports.activation.copy(), ref="local.ap04.test", issued=issued.isoformat(),
                    deadline=(issued + timedelta(minutes=30)).isoformat(),
                    expires=(issued + timedelta(days=365)).isoformat())
    monkeypatch.setattr(local, "read_record", lambda _: approval)
    if fault == "withdrawn":
        local.REVOKED.touch()
    if fault in ("actor", "scope"):
        approval["scope"][fault] = "other"
    args = (ports.active.evidence, ports.config.ref, ports.config.ref if fault == "current" else None,
            "wrong" if fault == "reference" else approval["ref"])
    if fault is None:
        assert ports.verify(*args).config == ports.config.ref
    else:
        with pytest.raises(ValueError):
            ports.verify(*args)


def test_failed_audit_readback_never_yields_receipt(ports, monkeypatch):
    monkeypatch.setattr(local, "persist", Mock())
    monkeypatch.setattr(local, "read_record", lambda _: {})
    with pytest.raises(ValueError):
        ports.audit(ports.active.evidence, dict(result="controlled"))
    assert not ports.receipts


def test_prepare_releases_both_grants_on_exception(monkeypatch):
    db = local.RuntimeConnections({}, readonly=False)
    db.check = Mock()
    execute = Mock()
    monkeypatch.setattr(local, "admin", execute)
    with pytest.raises(RuntimeError):
        with db.preparation():
            raise RuntimeError("storage failure")
    assert [call.args[0].split()[0] for call in execute.call_args_list] == ["GRANT", "GRANT", "REVOKE", "REVOKE"]
    assert db.check.call_count == 3


@pytest.mark.parametrize("revision", [0, 1, 2])
def test_conflicting_history_blocks_overwrite(ports, revision):
    service = Mock()
    service.get_runtime_pointer.return_value = SimpleNamespace(
        last_revision=revision, current=ports.config.ref.model_copy(update={"digest": "f" * 64}),
        model_dump_json=lambda: "{}")
    with pytest.raises(ValueError):
        local.inspect_slot(service, ports.active.evidence, ports.config)
    service.prepare_runtime_config.assert_not_called()


@pytest.mark.parametrize("fault", ["pid", "properties", "stopped", "artifact"])
def test_private_session_rechecks_files_and_listener(ports, monkeypatch, tmp_path_factory, fault):
    # Leave room for the full digest directory under a Windows sandbox's long TEMP root.
    tmp_path = tmp_path_factory.mktemp("ap4")
    monkeypatch.setattr(host, "STOP", tmp_path / "stop")
    monkeypatch.setattr(host, "STORE", tmp_path)
    row = dict(config=ports.config.ref.model_dump(), pid=5, port=6, properties=host.fingerprint(host.SETTINGS))
    monkeypatch.setattr(host, "read_record", lambda _: row)
    monkeypatch.setattr(host, "listener", lambda pid, port: fault != "pid")
    cfg = ports.config
    cfg.obda, cfg.ontology = "mapped", b"ttl"
    cfg.obda_digest, cfg.ontology_digest = host.fingerprint("mapped"), host.fingerprint("ttl")
    folder = host.bundle(cfg, create=True)
    assert "password" not in (folder / "ontop.properties").read_text()
    if fault == "stopped":
        host.STOP.touch()
    if fault == "properties":
        row["properties"] = "different"
    if fault == "artifact":
        (folder / "mapping.obda").write_bytes(b"drift")
    with pytest.raises(ValueError):
        host.session_for(cfg)


@pytest.mark.parametrize("fault", [None, "extra", "or", "missing", "all"])
def test_count_requires_exact_sql_join(fault):
    sql = ("SELECT COUNT(DISTINCT(v3.`shift_id1m3`)) AS `v2` FROM "
           "((SELECT 'A' AS `shift_id1m3` FROM (SELECT 1 ) tdummy )UNION ALL "
           "(SELECT 'B' AS `shift_id1m3` FROM (SELECT 1 ) tdummy )) v3, `work_center_shifts` v4 "
           "WHERE v3.`shift_id1m3` = v4.`shift_id`")
    if fault is None:
        local.check_bounds(sql, ["A", "B"], "COUNT")
        return
    if fault == "or":
        sql += " OR TRUE"
    if fault == "all":
        sql = sql.split(" WHERE")[0]
    with pytest.raises(ValueError):
        local.check_bounds(sql, {"extra": ["A"], "missing": ["A", "B", "C"]}.get(fault, ["A", "B"]), "COUNT")


def test_existing_preparation_only_exports_exact_snapshot(ports, monkeypatch):
    service = Mock()
    service.export_candidate.return_value = ports.config
    ports.config.obda_digest = "b" * 64
    ports.config.ontology_digest = "c" * 64
    status = SimpleNamespace(ref=ports.config.ref, status="PREPARED")
    monkeypatch.setattr(local, "runtime", lambda *_: service)
    monkeypatch.setattr(local, "inspect_slot", lambda *_: status)
    local.prepare(ports.deps, Mock(), ports.config)
    service.prepare_runtime_config.assert_not_called()
    service.export_candidate.assert_called_once_with(ports.active.evidence, ports.config.ref)


def test_active_retry_checks_receipt_without_second_write(ports, monkeypatch):
    service, db, deployment = Mock(), Mock(), Mock()
    status = SimpleNamespace(status="ACTIVE", binding=Mock(), activation_event_ref="bound")
    ports.active.instance = "instance"
    ports.deps.observe = Mock()
    ports.config.dependencies = SimpleNamespace(mapping_approval_ref="release")
    status.dependencies = ports.config.dependencies
    deployment.resolve.return_value.binding = status.binding
    audit = Mock()
    monkeypatch.setattr(local, "LocalPorts", lambda *_: ports)
    monkeypatch.setattr(local, "runtime", lambda *_: service)
    monkeypatch.setattr(local, "inspect_slot", lambda *_: status)
    monkeypatch.setattr(local, "check_audit", audit)
    monkeypatch.setattr(local.ap3, "check_upstream", Mock())
    monkeypatch.setattr(host, "check_components", Mock())
    monkeypatch.setattr(host, "LocalDeployment", lambda _: deployment)
    monkeypatch.setattr(host, "adapter", Mock())
    monkeypatch.setattr(ports, "approval", lambda: {"issued": "test"})
    local.control("activate", ports.deps, db, ports.config)
    audit.assert_called_once_with(ports, status)
    service.activate_runtime_config.assert_not_called()
    service.prepare_runtime_config.assert_not_called()
