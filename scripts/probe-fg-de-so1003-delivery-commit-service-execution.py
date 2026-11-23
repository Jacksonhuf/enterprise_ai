#!/usr/bin/env python3
"""R19 v1.138: F/G service-executions path after publish bootstrap for delivery-commit."""
import os
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ontoexec"))

DATA = ROOT / "ontoexec" / "data" / "platform.db"
if not DATA.is_file():
    raise SystemExit("ontoexec/data/platform.db required")


class _Auth:
    def __init__(self) -> None:
        self.principal = {
            "user_id": "u_manager",
            "roles": ["manager"],
            "application_id": "fg-probe-v138",
        }
        self.headers = {
            "Authorization": "Bearer probe-v138",
            "X-Delegation-Token": "stub",
            "X-Invocation-Purpose": "application_turn",
        }

    def check(self, *_args, **_kwargs):
        return {"decision": "ALLOW", "policy_revision": "probe-v138"}

    def native_principal(self):
        return self.principal

    def decide(self, _principal, _target, _action, _ctx):
        return {"decision": "ALLOW", "policy_revision": "probe-v138", "obligations": []}


def _mock_post(url, **_kwargs):
    class _Resp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {}

    return _Resp()


def main() -> None:
    os.environ.setdefault("DE_FG_DOWNSTREAM", "integrated")
    os.environ.setdefault("DE_DATA_DIR", str(ROOT / "ontoexec" / "data"))
    os.environ["DE_FG_URL"] = "http://127.0.0.1:9"
    from app import e  # noqa: E402
    from app.fg_service_invoke import execute_service_execution  # noqa: E402
    from app.fg_support import ensure_data_plane  # noqa: E402

    ensure_data_plane()
    sid, ver = "svc.delivery.commit-check", "1.0.0"
    if not any(
        s.get("service_id") == sid and s.get("version") == ver and s.get("status") == "PUBLISHED"
        for s in e.catalog()
    ):
        raise SystemExit("delivery-commit must be PUBLISHED after ensure_data_plane")
    body = {
        "service_ref": {"service_id": "svc.delivery.commit-check", "version": "1.0.0"},
        "arguments": {"order_id": "SO1003", "plant_id": "PLANT1"},
        "channel": "default",
    }
    with patch("app.fg_events.httpx.post", side_effect=_mock_post):
        payload = execute_service_execution(
            _Auth(),
            f"probe-so1003-svc-exec-{uuid.uuid4().hex[:10]}",
            body,
        )
    if payload.get("status") != "SUCCESS":
        raise SystemExit(f"service-executions failed: {payload}")
    data = payload.get("result") or {}
    if data.get("can_commit") is not True:
        raise SystemExit(f"SC-012 expected can_commit true, got {data!r}")
    print("OK: SO1003 delivery-commit via service-executions (published)")
    print(f"  can_commit={data.get('can_commit')}")


if __name__ == "__main__":
    main()