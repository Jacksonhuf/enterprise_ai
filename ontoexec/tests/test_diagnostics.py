"""诊断端点：联调时一眼看清模式、资产来源、Mock 是否被允许。"""
from __future__ import annotations

import pytest

from app import api


def test_diagnostics_reports_modes(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "mock")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.delenv("DE_A4_MODE", raising=False)

    out = api.health_diagnostics()
    assert out["modes"] == {"c2": "mock", "g1": "mock", "a4": "legacy"}
    assert out["c2_mock_allowed"] is True
    assert out["asset_source"] == "local assets.json"
    assert out["local_assets"] >= 1
    assert out["services"] >= 1


def test_diagnostics_reflects_formal_modes(monkeypatch):
    monkeypatch.setenv("DE_C2_MODE", "inproc")
    monkeypatch.setenv("DE_G1_MODE", "mock")
    monkeypatch.setenv("DE_A4_MODE", "abc")

    out = api.health_diagnostics()
    assert out["modes"]["c2"] == "inproc"
    assert out["c2_mock_allowed"] is False
    assert out["asset_source"] == "A4_EXECUTION_CONTEXT"
    # 未配 URL 时不应抛异常，而是把错误放进诊断
    assert out["a4_config_error"]
