#!/usr/bin/env python3
"""Run core R19 integrated-order checks without pytest."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fg-integrated-orders-core-") as tmp:
        data = Path(tmp)
        source = data / "upstream_src"
        source.mkdir()
        shutil.copy2(ROOT / "data/upstream_src/create-database.sql", source)
        os.environ.update(
            {
                "DE_DATA_DIR": str(data),
                "DE_UPSTREAM_DIR": str(data),
                "DE_FG_DOWNSTREAM": "integrated",
                "DE_C2_MODE": "mock",
                "DE_G1_MODE": "mock",
                "DE_FG_URL": "http://fg-fixture.invalid",
                "COGNARA_SERVICE_TOKEN": "integrated-orders-core-only",
            }
        )

        sys.path.insert(0, str(ROOT))
        from app import e, scenario, store
        from app.fg_support import ensure_data_plane
        from app.fg_idempotency import request_digest
        from app.fg_api import app
        from starlette.testclient import TestClient

        calls = []
        denied = set()

        def callback(url, **kwargs):
            body = kwargs.get("json") or {}
            calls.append((url, body))
            if url.endswith("identity/introspect"):
                payload = {
                    "active": True,
                    "principal_context": {
                        "tenant_id": "42",
                        "actor_user_id": kwargs["headers"]["X-Delegation-Token"],
                        "application_id": "orders-app",
                        "turn_id": "orders-turn",
                    },
                }
            elif url.endswith("authorization/check"):
                payload = {
                    "decision": (
                        "DENY"
                        if body.get("action") in denied
                        else "ALLOW"
                    ),
                    "policy_revision": "orders-core-v1",
                }
            elif url.endswith(("audit-events", "usage-events")):
                payload = {
                    "event_id": body["event_id"],
                    "receipt_status": "ACCEPTED",
                }
            else:
                raise AssertionError("unexpected outbound request")
            return httpx.Response(
                200,
                json=payload,
                request=httpx.Request("POST", url),
            )

        service = "svc.scenario.rush-insert"
        capacity_service = "svc.scenario.capacity-bottleneck"
        version = "1.0.0"

        def invoke_service(
            client,
            service_id,
            arguments,
            key=None,
            who="orders-user",
            version_id=version,
        ):
            return client.post(
                "/internal/v1/service-executions",
                json={
                    "service_ref": {
                        "service_id": service_id,
                        "version": version_id,
                    },
                    "channel": "INTERNAL_APPLICATION",
                    "arguments": arguments,
                    "correlation_context": {
                        "turn_id": "orders-turn",
                        "application_release_id": "orders-release",
                        "assistant_message_id": "orders-message",
                        "tool_call_id": "orders-call",
                    },
                },
                headers={
                    "Authorization": "Bearer integrated-orders-core-only",
                    "X-Delegation-Token": who,
                    "X-Request-ID": "integrated-orders-execution-1",
                    "X-Invocation-Purpose": "application_turn",
                    "Idempotency-Key": key or uuid.uuid4().hex,
                },
            )

        def invoke(client, order, key=None, who="orders-user"):
            return invoke_service(
                client,
                service,
                {"order_id": order},
                key=key,
                who=who,
            )

        store.init()
        ensure_data_plane()
        with patch("app.fg_api.httpx.post", side_effect=callback):
            with TestClient(app) as client:
                if not scenario.use_upstream():
                    print("integrated-order core selected the wrong data source")
                    return 1
                for service_id in (service, capacity_service):
                    store.save_release(
                        service_id,
                        version,
                        "INTERNAL_APPLICATION",
                        {},
                        "2026-11-23T00:00:00Z",
                    )

                so1003 = invoke(client, "SO1003")
                if so1003.status_code != 200:
                    print("SO1003 request failed", so1003.status_code)
                    return 1
                so1003_body = so1003.json()
                if (
                    so1003_body.get("status") != "SUCCESS"
                    or so1003_body.get("result", {}).get("gap") != 0
                    or so1003_body.get("result", {}).get("can_commit") is not True
                    or str(so1003_body.get("result", {}).get("earliest", ""))[:10]
                    != "2026-04-08"
                    or len(so1003_body.get("step_executions") or []) != 5
                    or not so1003_body.get("service_execution_id")
                    or so1003_body.get("service_ref")
                    != {
                        "service_id": service,
                        "version": version,
                    }
                    or not so1003_body.get("dependency_snapshot_ref")
                ):
                    print("SO1003 result did not match the SQL fixture")
                    return 1

                so1002 = invoke(client, "SO1002")
                if so1002.status_code != 200:
                    print("SO1002 request failed", so1002.status_code)
                    return 1
                so1002_body = so1002.json()
                if (
                    so1002_body.get("status") != "SUCCESS"
                    or so1002_body.get("result", {}).get("gap") != 180
                    or so1002_body.get("result", {}).get("can_commit") is not False
                    or str(so1002_body.get("result", {}).get("earliest", ""))[:10]
                    != "2026-04-12"
                ):
                    print("SO1002 result did not match the SQL fixture")
                    return 1
                first_steps = {
                    step.get("execution_id")
                    for step in so1003_body.get("step_executions") or []
                }
                second_steps = {
                    step.get("execution_id")
                    for step in so1002_body.get("step_executions") or []
                }
                if not first_steps.isdisjoint(second_steps):
                    print("SO1002/SO1003 reused D step executions")
                    return 1

                unknown = invoke(client, "SO1999")
                if (
                    unknown.status_code != 200
                    or unknown.json().get("status") != "EMPTY"
                    or unknown.json().get("result") is not None
                ):
                    print("unknown order was not an explicit empty result")
                    return 1

                key = uuid.uuid4().hex
                first = invoke(client, "SO1003", key)
                replay = invoke(client, "SO1003", key)
                conflict = invoke(client, "SO1002", key)
                if (
                    first.status_code != 200
                    or replay.status_code != 200
                    or replay.json() != first.json()
                    or conflict.status_code != 409
                    or conflict.json().get("error", {}).get("code")
                    != "IDEMPOTENCY_CONFLICT"
                ):
                    print("idempotency replay/conflict semantics failed")
                    return 1

                lookup_body = {
                    "operation": "SERVICE_EXECUTION",
                    "idempotency_key": key,
                    "request_digest": request_digest(
                        json.loads(first.request.content)
                    ),
                }
                lookup_headers = {
                    "Authorization": "Bearer integrated-orders-core-only",
                    "X-Delegation-Token": "orders-user",
                    "X-Request-ID": "integrated-orders-lookup-1",
                    "X-Invocation-Purpose": "execution_recovery",
                }
                completed = client.post(
                    "/internal/v1/execution-requests/lookup",
                    json=lookup_body,
                    headers=lookup_headers,
                )
                denied.add("service.invoke")
                blocked_lookup = client.post(
                    "/internal/v1/execution-requests/lookup",
                    json=lookup_body,
                    headers=lookup_headers,
                )
                denied.clear()
                if (
                    completed.status_code != 200
                    or completed.json().get("state") != "COMPLETED"
                    or completed.json().get("service_result") != first.json()
                    or blocked_lookup.status_code != 403
                    or "service_result" in blocked_lookup.json()
                ):
                    print("completed lookup did not recheck authorization")
                    return 1

                denied.add("service.invoke")
                usage_before = sum(
                    url.endswith("usage-events") for url, _ in calls
                )
                blocked = invoke(client, "SO1003", key)
                usage_after = sum(
                    url.endswith("usage-events") for url, _ in calls
                )
                denied.clear()
                if (
                    blocked.status_code != 403
                    or blocked.json().get("error", {}).get("code")
                    != "AUTHORIZATION_DENIED"
                    or usage_after != usage_before
                ):
                    print("cached replay did not recheck current authorization")
                    return 1

                cross_key = uuid.uuid4().hex
                caller_a = invoke(
                    client,
                    "SO1002",
                    cross_key,
                    who="caller-a",
                )
                caller_b = invoke(
                    client,
                    "SO1003",
                    cross_key,
                    who="caller-b",
                )
                if (
                    caller_a.status_code != 200
                    or caller_b.status_code != 200
                    or caller_a.json().get("result", {}).get("gap") != 180
                    or caller_b.json().get("result", {}).get("gap") != 0
                ):
                    print("cross-caller order results were mixed")
                    return 1
                caller_a_steps = {
                    step.get("execution_id")
                    for step in caller_a.json().get("step_executions") or []
                }
                caller_b_steps = {
                    step.get("execution_id")
                    for step in caller_b.json().get("step_executions") or []
                }
                if not caller_a_steps.isdisjoint(caller_b_steps):
                    print("cross-caller same key reused D step results")
                    return 1

                unavailable_versions = ("99.0.1", "99.0.2")
                retired_version = unavailable_versions[1]
                retired_definition = {
                    **e.detail(service, version),
                    "version": retired_version,
                }
                store.save_service(
                    retired_definition,
                    "2026-11-23T00:00:00Z",
                )
                e.publish(
                    service,
                    retired_version,
                    "INTERNAL_APPLICATION",
                )
                e.retire(service, retired_version, force=True)
                for version_id in unavailable_versions:
                    usage_before = sum(
                        url.endswith("usage-events") for url, _ in calls
                    )
                    response = invoke_service(
                        client,
                        service,
                        {"order_id": "SO1003"},
                        version_id=version_id,
                    )
                    usage_after = sum(
                        url.endswith("usage-events") for url, _ in calls
                    )
                    if (
                        response.status_code != 503
                        or response.json().get("error", {}).get("code")
                        != "CAPABILITY_UNAVAILABLE"
                        or usage_after != usage_before
                    ):
                        print("unavailable service version was not fail-closed")
                        return 1

                work_center = "WC_SMT_01"
                arguments = {
                    "work_center": work_center,
                    "load_hours": 20,
                    "overtime_hours": 2,
                }
                with closing(scenario.connect()) as database:
                    original = database.execute(
                        "SELECT overtime_cost_rate FROM work_centers "
                        "WHERE wc_id = ?",
                        (work_center,),
                    ).fetchone()
                    if original is None or original[0] is not None:
                        print("overtime fixture did not start as NULL")
                        return 1
                    try:
                        for rate, expected_cost, expected_ok in (
                            (None, None, None),
                            (0, 0, True),
                            (600, 1200, False),
                        ):
                            with database:
                                database.execute(
                                    "UPDATE work_centers "
                                    "SET overtime_cost_rate = ? "
                                    "WHERE wc_id = ?",
                                    (rate, work_center),
                                )
                            response = invoke_service(
                                client,
                                capacity_service,
                                arguments,
                            )
                            body = response.json()
                            result = body.get("result") or {}
                            if (
                                response.status_code != 200
                                or body.get("status") != "SUCCESS"
                                or result.get("capacity") != 14.4
                                or result.get("overloaded") is not True
                                or result.get("overtime_cost") != expected_cost
                                or result.get("overtime_ok") is not expected_ok
                                or len(body.get("step_executions") or []) != 4
                                or not body.get("service_execution_id")
                                or not body.get("dependency_snapshot_ref")
                            ):
                                print("overtime cost scenario failed")
                                return 1
                            if rate is None:
                                if "overtime_cost_rate" not in (
                                    result.get("overtime_missing") or []
                                ):
                                    print("missing overtime rate became known")
                                    return 1
                            elif result.get("overtime_missing") is not None:
                                print("known overtime rate reported as missing")
                                return 1
                    finally:
                        with database:
                            database.execute(
                                "UPDATE work_centers "
                                "SET overtime_cost_rate = ? "
                                "WHERE wc_id = ?",
                                (original[0], work_center),
                            )

        print(
            json.dumps(
                {
                    "status": "PASS",
                    "so1003_gap": 0,
                    "so1002_gap": 180,
                    "unknown_order": "EMPTY",
                    "idempotency_conflict": 409,
                    "completed_lookup_rechecked": True,
                    "cached_replay_rechecked": True,
                    "cross_caller_steps_isolated": True,
                    "overtime_rate_cases": 3,
                    "unavailable_versions_fail_closed": 2,
                    "data_source": "repository-sql",
                },
                ensure_ascii=False,
            )
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
