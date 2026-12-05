"""#391 进程内 C2 适配器测试（宿主注入 AbcProviders 的等价替身）。"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from types import SimpleNamespace
import unittest

import pytest

try:
    import cognitive_platform.domains.c_resources.c2_model  # noqa: F401
except ImportError as exc:
    raise unittest.SkipTest(
        "进程内 C2 需要 A/B/C 的 c2_model（在 A/B/C 运行环境执行）"
    ) from exc

from app import c2_inproc, d, resolver  # noqa: E402


@dataclass
class _StubStatus:
    status: str
    ref: object


class _StubQuery:
    def __init__(self, rows, call_id="call-1"):
        self._rows = rows
        self._call_id = call_id

    def execute_semantic_query(self, evidence, request):
        rows = tuple({k: SimpleNamespace(value=v) for k, v in row.items()} for row in self._rows)
        # 用轻量替身：适配器只按属性读取，避免构造完整 RuntimeStatus
        return SimpleNamespace(
            call_id=self._call_id,
            config=SimpleNamespace(ref=request.config),
            scope_ref="scope:test-1",
            rows=rows,
            has_more=False,
        )


class _StubProviders:
    def __init__(self, rows, status="ACTIVE"):
        self._rows = rows
        self._status = status

    def c2_status(self, evidence, key):
        from cognitive_platform.domains.c_resources.c2_model import ConfigRef

        ref = ConfigRef(key=key, revision=1, digest="0" * 64)
        return _StubStatus(self._status, ref)

    def c2_query(self):
        raise AssertionError("不应直接调用")


def _providers(rows, status="ACTIVE"):
    p = _StubProviders(rows, status)
    p.c2_query = _StubQuery(rows)
    return p


def _env(**over):
    base = {
        "task_id": f"tsk_c2in_{uuid.uuid4().hex[:10]}",
        "capability_type": "RELATIONAL_SEMANTIC_QUERY",
        "target": {"asset_id": "a" * 32},
        "payload": {"object_item": "customer", "field_item": "places"},
        "execution_options": {"limit": 10},
        "correlation_context": {"request_id": "req_c2in"},
        "principal_context": {"user_id": "u_manager", "roles": ["manager"]},
    }
    base.update(over)
    return base


@pytest.fixture(autouse=True)
def _clean():
    c2_inproc.reset()
    resolver.reset()
    yield
    c2_inproc.reset()
    resolver.reset()


def test_inproc_query_maps_rows_and_records_reconciliation(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "inproc")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "legacy")
    c2_inproc.configure(_providers([{"customer": "CUST_VIP_01", "places": "华东"}]))
    resolver.reset()

    # 资产需要 mapping_version 才能构造 RuntimeKey；用替身避免改真实 assets.json
    from app import d1
    asset_id = "a" * 32
    base_asset = next(iter(d1._assets().values()))
    fake = {asset_id: {**base_asset, "id": asset_id, "mapping_version": "map_supplychain_v3"}}
    monkeypatch.setattr(d1, "_assets", lambda: fake)

    token = c2_inproc.evidence_var.set({"authorization": "test"})
    try:
        result, status = d.handle(_env(target={"asset_id": asset_id}))
    finally:
        c2_inproc.evidence_var.reset(token)

    assert status == 200 and result["status"] == "SUCCESS", result
    assert result["data"]["row_count"] == 1
    assert result["data"]["rows"][0]["customer"] == "CUST_VIP_01"
    assert result["data"]["c2"]["scope_ref"] == "scope:test-1"

    from app import store
    ev = store.get_evidence(result["evidence_ref"])
    assert ev["c2"]["call_id"]
    assert ev["c2"]["config_ref"]
    assert ev["c2"]["scope_ref"] == "scope:test-1"


def test_inproc_rejects_filters(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "inproc")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "legacy")
    c2_inproc.configure(_providers([]))
    resolver.reset()

    from app import d1
    asset_id = "a" * 32
    base_asset = next(iter(d1._assets().values()))
    fake = {asset_id: {**base_asset, "id": asset_id, "mapping_version": "map_x"}}
    monkeypatch.setattr(d1, "_assets", lambda: fake)

    token = c2_inproc.evidence_var.set({"authorization": "test"})
    try:
        result, status = d.handle(_env(target={"asset_id": asset_id},
                                       payload={"object_item": "customer",
                                                "filters": [{"property": "x", "operator": "eq", "value": 1}]}))
    finally:
        c2_inproc.evidence_var.reset(token)

    assert result["status"] == "FAILED"
    assert (result.get("error") or {}).get("code") == "INVALID_REQUEST"


def test_inproc_inactive_config_fails_closed(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "inproc")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "legacy")
    c2_inproc.configure(_providers([], status="STALE"))
    resolver.reset()

    from app import d1
    asset_id = "b" * 32
    base_asset = next(iter(d1._assets().values()))
    fake = {asset_id: {**base_asset, "id": asset_id, "mapping_version": "map_x"}}
    monkeypatch.setattr(d1, "_assets", lambda: fake)

    token = c2_inproc.evidence_var.set({"authorization": "test"})
    try:
        result, status = d.handle(_env(target={"asset_id": asset_id}))
    finally:
        c2_inproc.evidence_var.reset(token)

    assert result["status"] == "FAILED"
    assert (result.get("error") or {}).get("code") == "CAPABILITY_UNAVAILABLE"


def test_inproc_without_evidence_is_rejected(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "inproc")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    c2_inproc.configure(_providers([]))
    resolver.reset()

    from app import d1
    asset_id = "c" * 32
    base_asset = next(iter(d1._assets().values()))
    fake = {asset_id: {**base_asset, "id": asset_id, "mapping_version": "map_x"}}
    monkeypatch.setattr(d1, "_assets", lambda: fake)

    result, status = d.handle(_env(target={"asset_id": asset_id}))
    assert result["status"] == "FAILED"
    assert (result.get("error") or {}).get("code") in ("AUTHORIZATION_DENIED", "ASSET_UNAVAILABLE")
