#!/usr/bin/env python3
"""Exercise the isolated F/G stage from asset selection through evidence readback."""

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
ONTOP_SERVICE = "cognara-abc-ontop"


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
    signature = hmac.new(
        secret.encode(), f"{header}.{claims}".encode(), hashlib.sha256
    ).digest()
    return f"{header}.{claims}.{encode(signature)}"


def http_call(
    method: str,
    url: str,
    *,
    token: str,
    body: dict | None = None,
    timeout: int = 30,
) -> tuple[int, bytes, str]:
    raw = None if body is None else json.dumps(body).encode()
    request = Request(
        url,
        method=method,
        data=raw,
        headers={
            "Authorization": "Bearer " + token,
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
    token: str,
    body: dict | None = None,
    expected: int = 200,
    timeout: int = 30,
    attempts: int = 1,
) -> dict:
    for attempt in range(attempts):
        status, raw, _ = http_call(method, url, token=token, body=body, timeout=timeout)
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError as error:
            raise AssertionError(f"{method} {url}: invalid JSON at HTTP {status}") from error
        if status == expected:
            return parsed
        if status not in (502, 503) or attempt + 1 == attempts:
            raise AssertionError(f"{method} {url}: HTTP {status}: {parsed}")
        time.sleep(1)
    raise AssertionError(f"{method} {url}: retry budget exhausted")


def insert_token(database: Path, token: str, user: str, identifier: str) -> None:
    expires = (datetime.now(UTC) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(database) as connection:
        connection.execute(
            """INSERT INTO auth_tokens
               (id, user_id, token, token_type, expires_at, is_revoked)
               VALUES (?, ?, ?, 'access_token', ?, 0)""",
            (identifier, user, token, expires),
        )


def wait_for_service(active: bool) -> None:
    for _ in range(40):
        state = subprocess.run(
            ["systemctl", "is-active", ONTOP_SERVICE],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if (state == "active") == active:
            return
        time.sleep(0.5)
    raise RuntimeError("Ontop service did not reach the requested state")


def wait_for_abc(abc_url: str) -> None:
    for _ in range(40):
        try:
            with urlopen(abc_url.rstrip("/") + "/readyz", timeout=2) as response:
                if response.status == 200:
                    return
        except (HTTPError, URLError):
            pass
        time.sleep(0.5)
    raise RuntimeError("A/B/C did not recover after the Ontop fault")


def create_grant(base: str, token: str, action: str) -> dict:
    return json_call(
        "POST",
        base + "/api/v1/cognitive/governance/grants",
        token=token,
        body={
            "subject_type": "USER",
            "subject_id": USERS["3"],
            "resource_type": "APPLICATION",
            "resource_id": APP,
            "action": action,
            "scope": "east",
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser()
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
    parser.add_argument("--abc-url", default="http://127.0.0.1:18082")
    parser.add_argument("--skip-chat", action="store_true")
    parser.add_argument("--exercise-fault", action="store_true")
    args = parser.parse_args()

    secret = read_env(args.weknora_env)["JWT_SECRET"]
    tokens = {tenant: access_token(secret, tenant, user) for tenant, user in USERS.items()}
    identifiers = {tenant: f"codex-fg-{tenant}-{uuid4().hex}" for tenant in USERS}
    summary: dict = {"catalog": {}, "release": {}, "execution": {}, "revocation": {}}
    created_grants: list[str] = []

    for database in (args.stage_database, args.abc_database):
        for tenant, token in tokens.items():
            insert_token(database, token, USERS[tenant], identifiers[tenant])
    primary = tokens["3"]
    try:
        for tenant in ("1", "2", "3"):
            selected = json_call(
                "GET",
                args.fg_url + "/api/v1/cognitive/selectors/assets?limit=20",
                token=tokens[tenant],
                attempts=3,
            )
            ids = {item.get("asset_id") for item in selected.get("items", [])}
            summary["catalog"][tenant] = {
                "status": 200,
                "visible": ASSET in ids,
                "item_count": len(ids),
            }

        context = json_call(
            "GET",
            args.fg_url
            + f"/api/v1/cognitive/selectors/assets/{ASSET}/context?level=EXECUTION_CONTEXT",
            token=primary,
        )
        if context.get("execution_readiness") != "READY":
            raise AssertionError(f"asset context is not ready: {context}")
        summary["catalog"]["execution_context"] = "READY"

        for action in ("application.edit", "application.publish"):
            created_grants.append(create_grant(args.fg_url, primary, action)["grant_id"])

        current = json_call(
            "GET",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}",
            token=primary,
        )
        draft = current["draft"]
        draft["basic"]["description"] = "A4 asset + controlled D/E execution acceptance 2026-12-05"
        draft["model_prompt"]["prompt"] = (
            "仅使用已授权能力。统计客户订单数量必须调用 cognitive_execute_relational；"
            "这是一个执行任务，不允许直接用自然语言回答。asset_id 必须精确为 "
            f"{ASSET}，object_item 必须为 customer-order，operation 必须为 COUNT。"
        )
        draft["capability_refs"] = {
            "asset_refs": [{"asset_id": ASSET}],
            "service_refs": [],
            "tool_names": ["cognitive_execute_relational"],
        }
        saved = json_call(
            "PUT",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}",
            token=primary,
            body={"expected_draft_revision": current["draft_revision"], **draft},
        )
        revision = saved["draft_revision"]
        check = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/release-checks",
            token=primary,
            body={"expected_draft_revision": revision},
        )
        if check.get("status") != "PASS":
            raise AssertionError(f"release check blocked: {check}")
        current_release = current.get("current_release_id")
        release = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/releases",
            token=primary,
            body={
                "check_id": check["check_id"],
                "expected_draft_revision": revision,
                "expected_current_release_id": current_release,
                "release_note": "A4 + D/E preproduction acceptance",
            },
        )
        summary["release"] = {
            "status": "PASS",
            "release_id": release["release_id"],
            "asset_refs": release["config_snapshot"]["capability_refs"]["asset_refs"],
            "service_refs": release["config_snapshot"]["capability_refs"]["service_refs"],
        }

        session = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/sessions",
            token=primary,
            body={"title": "A4 C2 acceptance"},
        )
        session_id = session["session_id"]
        if not args.skip_chat:
            status, raw, content_type = http_call(
                "POST",
                args.fg_url + f"/api/v1/agent-chat/{session_id}",
                token=primary,
                body={
                    "query": (
                        "执行任务：请立即调用 cognitive_execute_relational，"
                        f"asset_id 必须为 {ASSET}，object_item 为 customer-order，"
                        "operation 为 COUNT，不要直接回答。"
                    )
                },
                timeout=180,
            )
            if status != 200:
                raise AssertionError(
                    f"chat failed at HTTP {status}: {raw.decode('utf-8', 'replace')[:1000]}"
                )
            detail = json_call(
                "GET",
                args.fg_url + f"/api/v1/sessions/{session_id}",
                token=primary,
            )
            messages = detail.get("messages") or detail.get("session", {}).get("messages") or []
            assistant = next(
                (item for item in reversed(messages) if item.get("role") == "assistant"),
                None,
            )
            if not assistant or not assistant.get("execution_id"):
                raise AssertionError(f"assistant execution evidence missing: {detail}")
            execution_id = assistant["execution_id"]
            evidence = json_call(
                "GET",
                args.fg_url
                + f"/api/v1/cognitive/evidence/{execution_id}?"
                + urlencode({"session_id": session_id, "message_id": assistant["id"]}),
                token=primary,
            )
            summary["execution"] = {
                "session_id": session_id,
                "content_type": content_type,
                "execution_id": execution_id,
                "execution_ids": assistant.get("execution_ids") or [],
                "result_present": bool(assistant.get("result")),
                "evidence_execution_id": evidence.get("execution_id"),
            }

        if args.exercise_fault and not args.skip_chat:
            subprocess.run(["systemctl", "stop", ONTOP_SERVICE], check=True)
            wait_for_service(False)
            fault_session = json_call(
                "POST",
                args.fg_url + f"/api/v1/cognitive/apps/{APP}/sessions",
                token=primary,
                body={"title": "A4 C2 fault acceptance"},
            )
            fault_status, fault_raw, _ = http_call(
                "POST",
                args.fg_url + f"/api/v1/agent-chat/{fault_session['session_id']}",
                token=primary,
                body={
                    "query": (
                        "执行任务：请调用 cognitive_execute_relational，"
                        f"asset_id 为 {ASSET}，object_item 为 customer-order，"
                        "operation 为 COUNT。"
                    )
                },
                timeout=180,
            )
            if fault_status not in (502, 503, 504):
                raise AssertionError(
                    f"Ontop fault did not fail closed at F/G: HTTP {fault_status} "
                    f"{fault_raw.decode('utf-8', 'replace')[:500]}"
                )
            subprocess.run(["systemctl", "start", ONTOP_SERVICE], check=True)
            wait_for_service(True)
            wait_for_abc(args.abc_url)
            recovery_session = json_call(
                "POST",
                args.fg_url + f"/api/v1/cognitive/apps/{APP}/sessions",
                token=primary,
                body={"title": "A4 C2 recovery acceptance"},
            )
            recovery_status, recovery_raw, _ = http_call(
                "POST",
                args.fg_url + f"/api/v1/agent-chat/{recovery_session['session_id']}",
                token=primary,
                body={
                    "query": (
                        "执行任务：请调用 cognitive_execute_relational，"
                        f"asset_id 为 {ASSET}，object_item 为 customer-order，"
                        "operation 为 COUNT。"
                    )
                },
                timeout=180,
            )
            if recovery_status != 200:
                raise AssertionError(
                    f"F/G did not recover after Ontop restart: HTTP {recovery_status} "
                    f"{recovery_raw.decode('utf-8', 'replace')[:500]}"
                )
            summary["fault"] = {
                "status": fault_status,
                "recovered": True,
                "recovery_session_id": recovery_session["session_id"],
            }

        for grant_id in created_grants:
            json_call(
                "DELETE",
                args.fg_url + f"/api/v1/cognitive/governance/grants/{grant_id}",
                token=primary,
            )
        denied_status, denied_raw, _ = http_call(
            "PUT",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}",
            token=primary,
            body={"expected_draft_revision": revision, **draft},
        )
        if denied_status != 403:
            raise AssertionError(
                f"revoked edit grant remained usable: HTTP {denied_status} "
                f"{denied_raw.decode('utf-8', 'replace')[:500]}"
            )
        for action in ("application.edit", "application.publish"):
            create_grant(args.fg_url, primary, action)
        summary["revocation"] = {"status": denied_status, "restored": True}
    finally:
        if args.exercise_fault:
            subprocess.run(
                ["systemctl", "start", ONTOP_SERVICE],
                capture_output=True,
                check=False,
            )
        for database in (args.stage_database, args.abc_database):
            with sqlite3.connect(database) as connection:
                connection.executemany(
                    "DELETE FROM auth_tokens WHERE id=?",
                    ((identifier,) for identifier in identifiers.values()),
                )

    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
