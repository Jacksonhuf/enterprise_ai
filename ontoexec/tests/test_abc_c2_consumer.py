"""Offline INT-02 AbcProviders C2 consumer wiring for D/E (Issue #240)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ONTOEXEC = Path(__file__).resolve().parents[1]
ROOT = ONTOEXEC.parent
ONTOLOGY_ROOT = ROOT / "modules" / "ontologymodel"
ONTOLOGY_SRC = ONTOLOGY_ROOT / "backend" / "src"

for path in (str(ONTOEXEC), str(ONTOLOGY_SRC), str(ONTOLOGY_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

from app import abc_c2, d2, d3, resolver, store  # noqa: E402
from app.errors import DeError  # noqa: E402
from scripts.poc.int02.verify_abc_provider import offline_only  # noqa: E402


@pytest.fixture
def offline_providers(tmp_path, monkeypatch):
    monkeypatch.setenv("DE_DATA_DIR", str(tmp_path / "de-data"))
    monkeypatch.setenv("DE_C2_MODE", "abc")
    import app.config as config
    import importlib

    importlib.reload(config)
    importlib.reload(store)
    store.init()
    resolver.reset()

    with offline_only():
        from backend.tests.fixtures.int02_provider import KEY, OfflineScene, S1

        scene = OfflineScene()
        providers = scene.build()

        def evidence_factory(ctx):
            tag = (ctx or {}).get("evidence_tag", "first")
            return {
                "first": scene.security.first,
                "second": scene.security.second,
                "hidden": scene.security.hidden,
            }.get(tag)

        abc_c2.set_providers(providers, evidence_factory)
        yield scene, providers, KEY, S1
        resolver.reset()


def _envelope(scene, key, **ir_fields):
    return {
        "envelope": {
            "capability_type": "RELATIONAL_SEMANTIC_QUERY",
            "payload": {
                "runtime_key": {
                    "asset_id": key.asset_id,
                    "mapping_id": key.mapping_id,
                },
                "query_ir": {
                    "shape": "ONE_HOP",
                    "object_item": "order",
                    "field_item": "related",
                    **ir_fields,
                },
            },
            "principal_context": {"user_id": "offline-user"},
            "correlation_context": {"request_id": "call_offline_first"},
        },
        "limit": ir_fields.get("limit", 1),
        "asset": {
            "id": key.asset_id,
            "version": "v1",
            "mapping_version": "offline",
            "runtime_config_version": "1",
        },
        "asset_kind": "B1_MODEL",
        "obligations": [],
    }


def test_resolver_accepts_abc_mode(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "abc")
    resolver.reset()
    resolver.validate_config()
    assert resolver.c2().adapter_id == "c2-abc"
    assert resolver.mode()["c2"] == "abc"
    assert resolver.mode()["abc_providers_ready"] is False


def test_abc_c2_rejects_legacy_entity_query_ir(offline_providers):
    _, _, key, _ = offline_providers
    with pytest.raises(DeError) as exc:
        abc_c2.AbcC2Adapter().execute(
            {
                "runtime_key": {"asset_id": key.asset_id, "mapping_id": key.mapping_id},
                "query_ir": {
                    "entity_type": "CustomerOrder",
                    "filters": [{"property": "orderId", "operator": "eq", "value": "SO1001"}],
                },
            },
            {"limit": 1, "evidence_tag": "first", "request_id": "call_legacy"},
        )
    assert exc.value.code == "INVALID_REQUEST"
    assert exc.value.detail["rejected_field"] == "entity_type"


def test_abc_c2_one_hop_success_and_d3_upstream(offline_providers):
    scene, _, key, s1 = offline_providers
    resolved = _envelope(scene, key, subject=s1, limit=1)
    outcome = d2.dispatch(resolved)
    assert outcome["status"] == "PARTIAL"  # has_more=True at limit=1
    assert outcome["data"]["row_count"] == 1
    assert outcome["steps"][0]["adapter"] == "c2-abc"
    abc_meta = outcome["steps"][0]["abc"]
    assert abc_meta["call_id"] == "call_offline_first"
    assert abc_meta["config_ref"]["asset_id"] == key.asset_id
    assert abc_meta["scope_ref"]

    refs = d3.record(resolved, {**outcome, "execution_id": "exe_offline_1"}, "task_offline")
    saved = store.get_evidence(refs["evidence_id"])
    upstream = saved["upstream"]
    assert upstream["source"] == "ABC_PROVIDERS"
    assert upstream["abc_calls"][0]["call_id"] == "call_offline_first"
    assert upstream["abc_calls"][0]["config_ref"]["digest"] == abc_meta["config_ref"]["digest"]
    assert upstream["abc_calls"][0]["scope_ref"] == abc_meta["scope_ref"]


def test_abc_c2_empty_authorized_result(offline_providers):
    scene, providers, key, _ = offline_providers
    scene.security.ranges["second"] = (("urn:test:order/3",), ("urn:test:order/2",))
    try:
        resolved = _envelope(scene, key, limit=1)
        resolved["envelope"]["correlation_context"]["request_id"] = "call_offline_empty"
        # Force second evidence through ctx request_id path via monkeypatch on factory? use tag.
        adapter = abc_c2.AbcC2Adapter()
        out = adapter.execute(
            resolved["envelope"]["payload"],
            {
                "limit": 1,
                "evidence_tag": "second",
                "request_id": "call_offline_empty",
                "runtime_key": resolved["envelope"]["payload"]["runtime_key"],
            },
        )
        assert out["row_count"] == 0
        assert out["abc"]["status"] == "OK"
        assert out["abc"]["call_id"] == "call_offline_empty"
    finally:
        scene.security.ranges["second"] = (("urn:test:order/3",), ("urn:test:order/4",))


def test_abc_c2_out_of_scope_subject_is_denied(offline_providers):
    scene, _, key, _ = offline_providers
    with pytest.raises(DeError) as exc:
        abc_c2.AbcC2Adapter().execute(
            {
                "runtime_key": {"asset_id": key.asset_id, "mapping_id": key.mapping_id},
                "query_ir": {
                    "shape": "ONE_HOP",
                    "object_item": "order",
                    "field_item": "related",
                    "subject": "urn:test:order/1",
                    "limit": 1,
                },
            },
            {"limit": 1, "evidence_tag": "second", "request_id": "call_denied"},
        )
    assert exc.value.code == "AUTHORIZATION_DENIED"
    assert exc.value.detail["c2_code"] == "SCOPE_UNENFORCEABLE"


def test_abc_c2_requires_assembled_providers(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "abc")
    resolver.reset()
    with pytest.raises(DeError) as exc:
        resolver.c2().execute(
            {
                "runtime_key": {"asset_id": "a" * 32, "mapping_id": "synthetic-mapping"},
                "query_ir": {
                    "shape": "ONE_HOP",
                    "object_item": "order",
                    "field_item": "related",
                    "limit": 1,
                },
            },
            {"limit": 1, "request_id": "call_unset"},
        )
    assert exc.value.code == "CAPABILITY_UNAVAILABLE"
