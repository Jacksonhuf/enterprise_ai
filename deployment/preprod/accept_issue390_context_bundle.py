#!/usr/bin/env python3
"""Accept Issue #390 against the isolated pre-production A/B/C and F/G hosts."""

from __future__ import annotations

import argparse
import base64
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4


ASSET = "62c8b0ca15f840aca61cc627fd7fc2f6"
APP = "app_ffec80613efdc704d22c0ccd"
USERS = {
    "1": "0ffec731-52c9-4fbc-8783-7637b139ee21",
    "2": "dfd86252-612f-4fa9-84b7-3aed0963a97f",
    "3": "31290af9-38c0-428e-922e-19906617b07d",
}
ABC_SERVICE = "cognara-abc-trusted"
DE_SERVICE = "cognara-de-stage-378"
CONTENT_FAMILIES = {"B1", "B2", "B3", "C1"}


def read_env(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def access_token(secret: str, tenant: str, user: str) -> str:
    now = int(time.time())
    header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = encode(
        json.dumps(
            {
                "type": "access",
                "tenant_id": int(tenant),
                "user_id": user,
                "iss": "weknora",
                "aud": "cognitive-business",
                "iat": now,
                "exp": now + 900,
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = hmac.new(secret.encode(), f"{header}.{claims}".encode(), hashlib.sha256).digest()
    return f"{header}.{claims}.{encode(signature)}"


def delegation(signing_key: str, tenant: str, user: str, purpose: str) -> str:
    now = int(time.time())
    encoded = encode(
        json.dumps(
            {
                "tenant_id": tenant,
                "actor_user_id": user,
                "role": "user",
                "scope": "east",
                "groups": ["all-users"],
                "application_id": APP,
                "audience": "cognitive-business",
                "purpose": purpose,
                "iat": now,
                "expires": now + 300,
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = hmac.new(signing_key.encode(), encoded.encode(), hashlib.sha256).digest()
    return f"{encoded}.{encode(signature)}"


def call(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: dict | None = None,
    timeout: int = 30,
) -> tuple[int, bytes, str]:
    raw = None if body is None else json.dumps(body).encode()
    request = Request(
        url,
        method=method,
        data=raw,
        headers={
            "Accept": "application/json",
            **(headers or {}),
            **({"Content-Type": "application/json"} if raw is not None else {}),
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get_content_type()
    except HTTPError as error:
        return error.code, error.read(), error.headers.get_content_type()
    except URLError as error:
        raise RuntimeError(f"{method} {url}: {error.reason}") from error


def json_call(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    body: dict | None = None,
    expected: int | tuple[int, ...] = 200,
    timeout: int = 30,
) -> dict:
    expected_statuses = (expected,) if isinstance(expected, int) else expected
    status, raw, _ = call(method, url, headers=headers, body=body, timeout=timeout)
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError as error:
        raise AssertionError(f"{method} {url}: invalid JSON at HTTP {status}") from error
    if status not in expected_statuses:
        raise AssertionError(f"{method} {url}: HTTP {status}: {parsed}")
    return parsed


def insert_token(database: Path, token: str, user: str, identifier: str) -> None:
    expires = (datetime.now(UTC) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(database, timeout=10) as connection:
        connection.execute(
            """INSERT INTO auth_tokens
               (id, user_id, token, token_type, expires_at, is_revoked)
               VALUES (?, ?, ?, 'access_token', ?, 0)""",
            (identifier, user, token, expires),
        )


def content_families(bundle: dict) -> set[str]:
    result = set()
    for content in bundle.get("contents") or []:
        kind = content.get("asset_kind")
        if not isinstance(kind, str):
            continue
        if kind.startswith("B1_"):
            result.add("B1")
        elif kind.startswith("B2_"):
            result.add("B2")
        elif kind.startswith("B3"):
            result.add("B3")
        elif kind == "C1_RESOURCE":
            result.add("C1")
    return result


def bundle_request(
    abc_url: str,
    service_token: str,
    signing_key: str,
    tenant: str,
    *,
    exact: dict | None = None,
    budget: dict | None = None,
) -> tuple[int, dict]:
    body: dict[str, object] = {
        "references": [{"asset_id": ASSET, **({"exact": exact} if exact else {})}],
        "view": "CONSUMER",
        "level": "STANDARD",
        "depth": 1,
        "include_related": False,
    }
    if budget:
        body["budget"] = budget
    status, raw, _ = call(
        "POST",
        abc_url.rstrip("/") + "/api/a4/context-bundle",
        headers={
            "Authorization": "Bearer " + service_token,
            "X-Delegation-Token": delegation(
                signing_key, tenant, USERS[tenant], "application_turn"
            ),
            "X-Request-ID": "request-" + uuid4().hex,
        },
        body=body,
        timeout=20,
    )
    return status, json.loads(raw) if raw else {}


def service_ready(url: str) -> bool:
    try:
        with urlopen(url.rstrip("/") + "/readyz", timeout=2) as response:
            return response.status == 200
    except (HTTPError, URLError):
        return False


def wait_service(service: str, active: bool) -> None:
    for _ in range(60):
        state = subprocess.run(
            ["systemctl", "is-active", service],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if (state == "active") == active:
            return
        time.sleep(0.5)
    raise RuntimeError(f"{service} did not reach active={active}")


def wait_ready(url: str, expected: bool) -> None:
    for _ in range(60):
        if service_ready(url) == expected:
            return
        time.sleep(0.5)
    raise RuntimeError(f"{url} did not reach ready={expected}")


def create_grant(fg_url: str, token: str, action: str) -> str:
    out = json_call(
        "POST",
        fg_url + "/api/v1/cognitive/governance/grants",
        headers={"Authorization": "Bearer " + token},
        body={
            "subject_type": "USER",
            "subject_id": USERS["3"],
            "resource_type": "APPLICATION",
            "resource_id": APP,
            "action": action,
            "scope": "east",
        },
    )
    return out["grant_id"]


def assistant_message(detail: dict) -> dict:
    messages = detail.get("messages") or detail.get("session", {}).get("messages") or []
    assistant = next(
        (item for item in reversed(messages) if item.get("role") == "assistant"),
        None,
    )
    if assistant is None:
        raise AssertionError(f"assistant message missing: {detail}")
    return assistant


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--abc-url", default="http://127.0.0.1:18082")
    parser.add_argument("--fg-url", default="http://127.0.0.1:18085")
    parser.add_argument("--weknora-env", type=Path, default=Path("/opt/cognara/weknora.env"))
    parser.add_argument(
        "--stage-database",
        type=Path,
        default=Path("/opt/cognara/fg-stage-378/weknora.db"),
    )
    parser.add_argument(
        "--abc-database",
        type=Path,
        default=Path("/opt/cognara/weknora.db"),
    )
    parser.add_argument("--skip-chat", action="store_true")
    parser.add_argument("--exercise-fault", action="store_true")
    args = parser.parse_args()

    env = read_env(args.weknora_env)
    service_token = env["COGNARA_SERVICE_TOKEN"]
    signing_key = env["COGNARA_SIGNING_KEY"]
    tokens = {
        tenant: access_token(env["JWT_SECRET"], tenant, user)
        for tenant, user in USERS.items()
    }
    identifiers = {tenant: f"codex-390-{tenant}-{uuid4().hex}" for tenant in USERS}
    summary: dict[str, object] = {}
    created_grants: list[str] = []

    for database in (args.stage_database, args.abc_database):
        for tenant, token in tokens.items():
            insert_token(database, token, USERS[tenant], identifiers[tenant])

    primary = tokens["3"]
    try:
        discovery = json_call(
            "GET",
            args.abc_url
            + "/api/a4/assets?"
            + urlencode(
                {
                    "view": "CONSUMER",
                    "query": "客户订单",
                    "clues": json.dumps(["customer", "order"], ensure_ascii=False),
                    "limit": "10",
                }
            ),
            headers={
                "Authorization": "Bearer " + service_token,
                "X-Delegation-Token": delegation(
                    signing_key, "3", USERS["3"], "application_turn"
                ),
                "X-Request-ID": "request-" + uuid4().hex,
            },
        )
        matched = next(
            (item for item in discovery.get("items") or [] if item.get("asset_id") == ASSET),
            None,
        )
        if discovery.get("status") != "MATCHES" or matched is None:
            raise AssertionError(f"asset discovery failed: {discovery}")
        exact = matched.get("exact_reference")
        if not isinstance(exact, dict):
            raise AssertionError(f"asset discovery omitted Exact: {matched}")

        tenant_results = {}
        for tenant, expected in (("1", 200), ("2", 404), ("3", 200)):
            status, bundle = bundle_request(
                args.abc_url, service_token, signing_key, tenant, exact=exact
            )
            if status != expected:
                raise AssertionError(f"tenant {tenant} bundle returned HTTP {status}: {bundle}")
            tenant_results[tenant] = {
                "status": status,
                "completeness": bundle.get("completeness"),
            }
            if status == 200:
                families = content_families(bundle)
                if bundle.get("contract_revision") != "a4.context-bundle.consumer.v1":
                    raise AssertionError(f"tenant {tenant} contract mismatch: {bundle}")
                if not bundle.get("primary") or bundle["primary"][0].get("asset_id") != ASSET:
                    raise AssertionError(f"tenant {tenant} primary mismatch: {bundle}")
                if not families:
                    raise AssertionError(f"tenant {tenant} bundle returned no content: {bundle}")
                tenant_results[tenant]["content_families"] = sorted(families)
                tenant_results[tenant]["missing_content_families"] = sorted(
                    CONTENT_FAMILIES - families
                )
        summary["tenants"] = tenant_results

        wrong_exact = dict(exact)
        wrong_exact["digest"] = "0" * 64
        status, body = bundle_request(
            args.abc_url, service_token, signing_key, "3", exact=wrong_exact
        )
        if status != 404 or (body.get("error") or {}).get("code") != "ASSET_UNAVAILABLE":
            raise AssertionError(f"version mismatch did not fail closed: HTTP {status} {body}")
        summary["version_change"] = {
            "status": status,
            "code": body["error"]["code"],
        }

        status, body = bundle_request(
            args.abc_url,
            service_token,
            signing_key,
            "3",
            exact=exact,
            budget={"response_bytes": 1, "seconds": 5},
        )
        if status != 413 or (body.get("error") or {}).get("code") != "RESPONSE_LIMIT":
            raise AssertionError(f"budget limit did not fail closed: HTTP {status} {body}")
        summary["budget"] = {
            "status": status,
            "code": body["error"]["code"],
        }

        context_url = (
            args.fg_url
            + f"/api/v1/cognitive/selectors/assets/{ASSET}/context?"
            + urlencode({"level": "STANDARD"})
        )
        json_call(
            "GET",
            context_url,
            headers={"Authorization": "Bearer " + primary},
        )
        with sqlite3.connect(args.stage_database, timeout=10) as connection:
            connection.execute(
                "UPDATE auth_tokens SET is_revoked=1 WHERE id=?",
                (identifiers["3"],),
            )
        revoked = json_call(
            "GET",
            context_url,
            headers={"Authorization": "Bearer " + primary},
            expected=(401, 403),
        )
        summary["revocation"] = {
            "status": 200,
            "revoked_failed_closed": bool(revoked.get("error")),
        }
        with sqlite3.connect(args.stage_database, timeout=10) as connection:
            connection.execute(
                "UPDATE auth_tokens SET is_revoked=0 WHERE id=?",
                (identifiers["3"],),
            )

        for action in ("application.edit", "application.publish"):
            created_grants.append(create_grant(args.fg_url, primary, action))

        current = json_call(
            "GET",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}",
            headers={"Authorization": "Bearer " + primary},
        )
        draft = current["draft"]
        draft["basic"]["description"] = "Issue 390 real Bundle multi-step acceptance"
        draft["model_prompt"]["prompt"] = (
            "这是预生产验收任务。必须依次调用工具，不得跳过："
            "1) 先调用 cognitive_get_asset_context，读取客户订单模型的 STANDARD Bundle，"
            "保留 completeness、limits、warnings 和 missing_content_families；"
            f"asset_id 必须精确为 {ASSET}。"
            "2) 再调用 cognitive_execute_relational，object_item=customer-order，operation=COUNT。"
            "3) 最后再次调用 cognitive_execute_relational，object_item=customer-order，"
            "operation=LIST，limit=5。"
            "每次执行都使用同一个 asset_id。全部工具完成后再给出简短结论，"
            "明确说明 Bundle 是否 LIMITED 及缺失内容，不得补写未返回的 B2/B3/C1 定义，"
            "不得伪造执行结果。"
        )
        draft["capability_refs"] = {
            "asset_refs": [{"asset_id": ASSET}],
            "service_refs": [],
            "tool_names": [
                "cognitive_get_asset_context",
                "cognitive_execute_relational",
            ],
        }
        saved = json_call(
            "PUT",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}",
            headers={"Authorization": "Bearer " + primary},
            body={"expected_draft_revision": current["draft_revision"], **draft},
        )
        check = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/release-checks",
            headers={"Authorization": "Bearer " + primary},
            body={"expected_draft_revision": saved["draft_revision"]},
        )
        if check.get("status") != "PASS":
            raise AssertionError(f"release check failed: {check}")
        release = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/releases",
            headers={"Authorization": "Bearer " + primary},
            body={
                "check_id": check["check_id"],
                "expected_draft_revision": saved["draft_revision"],
                "expected_current_release_id": current.get("current_release_id"),
                "release_note": "Issue 390 Bundle + two-step execution",
            },
        )
        summary["release"] = {
            "release_id": release["release_id"],
            "asset_refs": release["config_snapshot"]["capability_refs"]["asset_refs"],
            "tool_names": release["config_snapshot"]["capability_refs"]["tool_names"],
        }

        if args.exercise_fault:
            subprocess.run(["systemctl", "stop", ABC_SERVICE], check=True)
            wait_service(ABC_SERVICE, False)
            try:
                status, raw, _ = call(
                    "GET",
                    context_url,
                    headers={"Authorization": "Bearer " + primary},
                )
                if status not in (502, 503, 504):
                    raise AssertionError(
                        f"A4 outage did not fail closed at F/G: HTTP {status} "
                        f"{raw.decode('utf-8', 'replace')[:500]}"
                    )
                summary["upstream_fault"] = {"status": status, "recovered": False}
            finally:
                subprocess.run(["systemctl", "start", ABC_SERVICE], check=True)
                wait_service(ABC_SERVICE, True)
                wait_ready(args.abc_url, True)
                subprocess.run(["systemctl", "start", DE_SERVICE], check=True)
                wait_service(DE_SERVICE, True)
            summary["upstream_fault"]["recovered"] = service_ready(args.abc_url)

        if not args.skip_chat:
            session = json_call(
                "POST",
                args.fg_url + f"/api/v1/cognitive/apps/{APP}/sessions",
                headers={"Authorization": "Bearer " + primary},
                body={"title": "Issue 390 Bundle multi-step"},
            )
            session_id = session["session_id"]
            status, raw, _ = call(
                "POST",
                args.fg_url + f"/api/v1/agent-chat/{session_id}",
                headers={"Authorization": "Bearer " + primary},
                body={
                    "query": (
                        "请按应用规则执行：先读取客户订单模型 Context Bundle，"
                        "再依次执行 COUNT 与 LIST，最后说明 Bundle 完整性和两次执行结果。"
                    )
                },
                timeout=240,
            )
            if status != 200:
                raise AssertionError(
                    f"multi-step chat failed: HTTP {status} "
                    f"{raw.decode('utf-8', 'replace')[:1000]}"
                )
            detail = json_call(
                "GET",
                args.fg_url + f"/api/v1/sessions/{session_id}",
                headers={"Authorization": "Bearer " + primary},
            )
            assistant = assistant_message(detail)
            execution_ids = list(
                dict.fromkeys(
                    assistant.get("execution_ids")
                    or ([assistant["execution_id"]] if assistant.get("execution_id") else [])
                )
            )
            if len(execution_ids) < 2:
                raise AssertionError(
                    f"multi-step chat returned fewer than two execution IDs: {assistant}"
                )
            evidence = []
            for execution_id in execution_ids:
                item = json_call(
                    "GET",
                    args.fg_url
                    + f"/api/v1/cognitive/evidence/{execution_id}?"
                    + urlencode(
                        {"session_id": session_id, "message_id": assistant["id"]}
                    ),
                    headers={"Authorization": "Bearer " + primary},
                )
                if item.get("execution_id") != execution_id:
                    raise AssertionError(
                        f"evidence readback mismatch for {execution_id}: {item}"
                    )
                evidence.append(item.get("execution_id"))
            if "LIMITED" not in json.dumps(assistant, ensure_ascii=False):
                raise AssertionError(
                    f"assistant did not preserve Bundle LIMITed state: {assistant}"
                )
            summary["multi_step"] = {
                "session_id": session_id,
                "execution_ids": execution_ids,
                "evidence_execution_ids": evidence,
                "result_present": bool(assistant.get("result")),
            }
    finally:
        if args.exercise_fault:
            subprocess.run(["systemctl", "start", ABC_SERVICE], capture_output=True, check=False)
            subprocess.run(["systemctl", "start", DE_SERVICE], capture_output=True, check=False)
        for grant_id in created_grants:
            try:
                json_call(
                    "DELETE",
                    args.fg_url + f"/api/v1/cognitive/governance/grants/{grant_id}",
                    headers={"Authorization": "Bearer " + primary},
                )
            except AssertionError:
                pass
        for database in (args.stage_database, args.abc_database):
            with sqlite3.connect(database, timeout=10) as connection:
                connection.executemany(
                    "DELETE FROM auth_tokens WHERE id=?",
                    ((identifier,) for identifier in identifiers.values()),
                )

    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
