from datetime import UTC, datetime
import importlib.util
from pathlib import Path
import time
from types import SimpleNamespace

import httpx
import pytest


def load(monkeypatch):
    path = Path(__file__).parents[1] / "deploy"
    monkeypatch.syspath_prepend(str(path))
    spec = importlib.util.spec_from_file_location("trial_preflight", path / "preflight_admin_trial.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("fault", [None, "inactive", "tenant", "release", "earlier-expiry"])
def test_checks_every_delegation_against_trusted_introspection(monkeypatch, fault):
    module = load(monkeypatch)
    expiry = time.time() + 300
    broker = SimpleNamespace(expires_at=expiry, service_token="test-only", delegations=dict.fromkeys(module.PURPOSES, "test-only"))
    expected = {"tenant_id": "t", "application_release_id": "r"}
    calls = []

    def post(url, **kwargs):
        purpose = kwargs["json"]["purpose"]
        calls.append(purpose)
        assert url.startswith("http://127.0.0.1:18081/") and kwargs["follow_redirects"] is False
        principal = {**expected, "expires_at": datetime.fromtimestamp(expiry + 20, UTC).isoformat()}
        active = True
        if len(calls) == 2:
            if fault == "inactive":
                active = False
            if fault == "tenant":
                principal["tenant_id"] = "other"
            if fault == "release":
                principal["application_release_id"] = "old"
            if fault == "earlier-expiry":
                principal["expires_at"] = datetime.fromtimestamp(expiry - 20, UTC).isoformat()
        return httpx.Response(200, request=httpx.Request("POST", url), json={"active": active, "principal_context": principal})

    if fault:
        with pytest.raises(ValueError):
            module.check_identity(broker, 18081, expected, post=post)
    else:
        module.check_identity(broker, 18081, expected, post=post)
    assert calls == list(module.PURPOSES)
