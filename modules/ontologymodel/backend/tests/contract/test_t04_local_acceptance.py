"""05N isolated controls. Never touch real host state, credentials or listeners."""

import asyncio
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

from scripts.initialization.supply_chain import local_02_ontop as host, local_02_specialties as audit
from scripts.initialization.supply_chain import local_02_stock as stock


def configuration(mapping, digest):
    ref = NS(key=NS(mapping_id=mapping), digest=digest, revision=1, model_dump=lambda: {"digest": digest})
    return NS(ref=ref)


@pytest.mark.parametrize("fault", ["stop", "activation", "global", "session", "listener"])
def test_stock_control_checked_again_at_transport(tmp_path_factory, monkeypatch, fault):
    tmp_path = tmp_path_factory.mktemp('n')
    monkeypatch.setattr(host, "STORE", tmp_path)
    monkeypatch.setattr(host, "STOP", tmp_path / "05e-stop")
    monkeypatch.setattr(host, "SESSION", tmp_path / "05e-session.dpapi")
    config = configuration(stock.STOCK, "a" * 64)
    other = configuration(stock.ap.RESULT_TARGET, "b" * 64)
    row = dict(config=config.ref.model_dump(), properties=host.fingerprint("settings"), pid=7, port=8)
    monkeypatch.setattr(host, "settings", lambda _: "settings")
    monkeypatch.setattr(host, "read_record", lambda _: row)
    monkeypatch.setattr(host, "bundle", lambda _: None)
    monkeypatch.setattr(host, "listener", lambda *_: True)
    assert host.session_for(config) == row
    transport = host.PrivateTransport(config)
    if fault == "stop":
        host.artifact(host.STOP, config).touch()
    elif fault == "activation":
        (tmp_path / ("05i-" + config.ref.digest + "-activation.revoked")).touch()
    elif fault == "global":
        (tmp_path / "05e-activation.revoked").touch()
    elif fault == "listener":
        monkeypatch.setattr(host, "listener", lambda *_: False)
    else:
        row["config"] = other.ref.model_dump()
    assert host.enabled(other) == (fault != "global")
    if fault in ("stop", "activation", "global"):
        assert not host.enabled(config)
        with pytest.raises(ValueError, match="withdrawn"):
            stock.Stock.activated(NS(config=config))
    with pytest.raises(ValueError, match="Wrong deployment"):
        asyncio.run(transport.handle_async_request(None))
    asyncio.run(transport.aclose())


@pytest.mark.parametrize("active", [True, False])
def test_status_loads_adapter_only_for_current_revision(monkeypatch, active):
    runner = Mock()
    runner.c2.get_runtime_pointer.return_value.current = object() if active else None
    runner.status.return_value = None
    monkeypatch.setattr(host, "LocalDeployment", Mock())
    monkeypatch.setattr(host, "adapter", Mock())
    stock.Stock.status_check(runner)
    assert runner.service.call_count == int(active)
    if active:
        runner.service.assert_called_once_with(host.adapter.return_value)


def test_specialty_accounts_do_not_duplicate_shift_access():
    erp, facts = (v[1] for v in audit.CapacityReads.domains.values())
    assert set(erp) - set(facts) == {"operation_dependencies"}
    assert len(erp) == 5 and len(facts) == 4 and "work_center_shifts" not in erp
    assert all(r == ("SELECT",) for r in (*erp.values(), *facts.values()))


@pytest.mark.parametrize("change", [None, "order-edge", "shift", "route", "inbound"])
def test_template_is_not_order_evidence(change):
    manifest, data, _ = audit.mg.inputs()
    rows = audit.mg.build_rows(manifest["observation"])
    for name in ("production_orders", "operations", "operation_dependencies"):
        rows[name] = [x for x in rows[name] if x["prod_order_id"] == "WO-01"]
    for name in ("routings", "routing_operations", "routing_operation_dependencies"):
        rows[name] = [x for x in rows[name] if x["routing_id"] == "RT-01"]
    for name in ("work_center_calendar", "work_center_shifts", "work_center_maintenance_schedule"):
        rows[name] = [x for x in rows[name] if x["wc_id"] == "WC-N1" and
                      x.get("work_date", "2026-06-10") == "2026-06-10"]
    args = rows, data["scenarios/scenarios"], data["scenarios/independent-oracle"], audit.mg.build_rows(manifest["observation"])
    if change == "inbound":
        rows["inventory_inbound"] = [x for x in rows["inventory_inbound"] if x["inbound_id"] != "IN-05"]
        with pytest.raises(ValueError, match="Incomplete inbound coverage"):
            audit.compare(*args)
        return
    if change is None:
        audit.compare(*args)
        return
    if change == "order-edge":
        rows["operation_dependencies"].clear()
    if change == "shift":
        rows["work_center_shifts"][0]["end_time"] = "17:00:00"
    if change == "route":
        rows["routings"][0]["effective_to"] = "2026-06-10"
    with pytest.raises(ValueError, match="dependency|Shift|route"):
        audit.compare(*args)
