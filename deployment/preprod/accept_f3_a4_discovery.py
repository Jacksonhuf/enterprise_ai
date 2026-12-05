#!/usr/bin/env python3
"""Accept F3 runtime discovery/context directly against the trusted A4 host."""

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
TENANT = "3"
USER = "31290af9-38c0-428e-922e-19906617b07d"
DE_SERVICE = "cognara-de-stage-378"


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


def access_token(secret: str) -> str:
    now = int(time.time())
    header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = encode(
        json.dumps(
            {
                "type": "access",
                "tenant_id": int(TENANT),
                "user_id": USER,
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


def delegation(signing_key: str, release_id: str = "") -> str:
    now = int(time.time())
    claims = {
        "tenant_id": TENANT,
        "actor_user_id": USER,
        "application_id": APP,
        "audience": "cognitive-business",
        "purpose": "application_turn",
        "iat": now,
        "expires": now + 300,
    }
    if release_id:
        claims["application_release_id"] = release_id
    encoded = encode(json.dumps(claims, separators=(",", ":")).encode())
    signature = hmac.new(
        signing_key.encode(), encoded.encode(), hashlib.sha256
    ).digest()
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
    expected: int = 200,
    timeout: int = 30,
) -> dict:
    status, raw, _ = call(method, url, headers=headers, body=body, timeout=timeout)
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError as error:
        raise AssertionError(f"{method} {url}: invalid JSON at HTTP {status}") from error
    if status != expected:
        raise AssertionError(f"{method} {url}: HTTP {status}: {parsed}")
    return parsed


def insert_token(database: Path, token: str, identifier: str) -> None:
    expires = (datetime.now(UTC) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(database) as connection:
        connection.execute(
            """INSERT INTO auth_tokens
               (id, user_id, token, token_type, expires_at, is_revoked)
               VALUES (?, ?, ?, 'access_token', ?, 0)""",
            (identifier, USER, token, expires),
        )


def create_grant(base: str, token: str, action: str) -> str:
    out = json_call(
        "POST",
        base + "/api/v1/cognitive/governance/grants",
        headers={"Authorization": "Bearer " + token},
        body={
            "subject_type": "USER",
            "subject_id": USER,
            "resource_type": "APPLICATION",
            "resource_id": APP,
            "action": action,
            "scope": "east",
        },
    )
    return out["grant_id"]


def wait_service(active: bool) -> None:
    for _ in range(40):
        state = subprocess.run(
            ["systemctl", "is-active", DE_SERVICE],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if (state == "active") == active:
            return
        time.sleep(0.5)
    raise RuntimeError("D/E stage did not reach the requested state")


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
    parser.add_argument("--abc-database", type=Path, default=Path("/opt/cognara/weknora.db"))
    args = parser.parse_args()

    env = read_env(args.weknora_env)
    token = access_token(env["JWT_SECRET"])
    auth = {"Authorization": "Bearer " + token}
    identifier = "codex-f3-a4-" + uuid4().hex
    created_grants: list[str] = []
    for database in (args.stage_database, args.abc_database):
        insert_token(database, token, identifier)
    try:
        direct_headers = {
            "Authorization": "Bearer " + env["COGNARA_SERVICE_TOKEN"],
            "X-Delegation-Token": delegation(env["COGNARA_SIGNING_KEY"]),
            "X-Request-ID": "request-" + uuid4().hex,
        }
        search_query = urlencode(
            {
                "view": "CONSUMER",
                "limit": "10",
                "query": "客户订单",
                "clues": json.dumps(["customer", "order"], ensure_ascii=False),
            }
        )
        for attempt in range(3):
            search_status, search_raw, _ = call(
                "GET",
                args.abc_url + "/api/a4/assets?" + search_query,
                headers=direct_headers,
            )
            if search_status != 503 or attempt == 2:
                break
            time.sleep(1)
        search = json.loads(search_raw) if search_raw else {}
        if search_status != 200 or search.get("status") != "MATCHES":
            raise AssertionError(
                f"A4 enhanced discovery failed: HTTP {search_status} {search}"
            )
        asset_ids = {item.get("asset_id") for item in search.get("items", [])}
        if ASSET not in asset_ids:
            raise AssertionError(f"expected asset missing from A4 search: {sorted(asset_ids)}")
        matched_asset = next(
            item for item in search["items"] if item.get("asset_id") == ASSET
        )
        for attempt in range(3):
            context_status, context_raw, _ = call(
                "GET",
                args.abc_url
                + f"/api/a4/assets/{ASSET}/context?"
                + urlencode({"level": "STANDARD", "view": "CONSUMER"}),
                headers=direct_headers,
            )
            if context_status != 503 or attempt == 2:
                break
            time.sleep(1)
        context = json.loads(context_raw) if context_raw else {}
        if context_status != 200 or (context.get("asset") or {}).get("asset_id") != ASSET:
            raise AssertionError(
                f"A4 direct context failed: HTTP {context_status} {context}"
            )

        for action in ("application.edit", "application.publish"):
            created_grants.append(create_grant(args.fg_url, token, action))
        current = json_call(
            "GET", args.fg_url + f"/api/v1/cognitive/apps/{APP}", headers=auth
        )
        draft = current["draft"]
        draft["basic"]["description"] = "F3 direct A4 runtime discovery acceptance"
        draft["model_prompt"]["prompt"] = (
            "仅使用已授权工具。必须先调用 cognitive_discover_assets 搜索“客户订单”，"
            "再对返回的第一个资产调用 cognitive_get_asset_context，level=STANDARD。"
            "不得调用执行工具，不得凭记忆回答。最终说明发现结果、匹配依据、资产版本和上下文来源。"
        )
        draft["capability_refs"] = {
            "asset_refs": [],
            "service_refs": [],
            "tool_names": [
                "cognitive_discover_assets",
                "cognitive_get_asset_context",
            ],
        }
        saved = json_call(
            "PUT",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}",
            headers=auth,
            body={"expected_draft_revision": current["draft_revision"], **draft},
        )
        check = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/release-checks",
            headers=auth,
            body={"expected_draft_revision": saved["draft_revision"]},
        )
        if check.get("status") != "PASS":
            raise AssertionError(f"tool-only release check failed: {check}")
        release = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/releases",
            headers=auth,
            body={
                "check_id": check["check_id"],
                "expected_draft_revision": saved["draft_revision"],
                "expected_current_release_id": current.get("current_release_id"),
                "release_note": "F3 direct A4 discovery",
            },
        )
        session = json_call(
            "POST",
            args.fg_url + f"/api/v1/cognitive/apps/{APP}/sessions",
            headers=auth,
            body={"title": "F3 direct A4 discovery"},
        )
        subprocess.run(["systemctl", "stop", DE_SERVICE], check=True)
        wait_service(False)
        chat_status, chat_raw, content_type = call(
            "POST",
            args.fg_url + f"/api/v1/agent-chat/{session['session_id']}",
            headers=auth,
            body={"query": "找出客户订单相关的正式资产，并读取其业务上下文。"},
            timeout=180,
        )
        if chat_status != 200:
            raise AssertionError(
                f"F3 direct A4 chat failed with D/E stopped: HTTP {chat_status} "
                f"{chat_raw.decode('utf-8', 'replace')[:1000]}"
            )
        detail = json_call(
            "GET",
            args.fg_url + f"/api/v1/sessions/{session['session_id']}",
            headers=auth,
        )
        messages = detail.get("messages") or detail.get("session", {}).get("messages") or []
        assistant = next(
            (item for item in reversed(messages) if item.get("role") == "assistant"),
            None,
        )
        resources = (assistant or {}).get("resource_uses") or []
        actions = {
            (item.get("type"), item.get("id"), item.get("action"))
            for item in resources
            if isinstance(item, dict)
        }
        required = {
            ("ASSET", ASSET, "asset.discover"),
            ("ASSET", ASSET, "asset.context.read"),
        }
        if not required <= actions:
            raise AssertionError(f"F3 read-only A4 resources missing: {actions}")

        summary = {
            "a4_search": {
                "status": 200,
                "match_status": search.get("status"),
                "ambiguous": search.get("ambiguous"),
                "item_count": len(search.get("items", [])),
            },
            "a4_context": {
                "status": 200,
                "asset_id": ASSET,
                "resolved_version": (matched_asset.get("version") or {}).get(
                    "package_version"
                ),
            },
            "release": {
                "status": "PASS",
                "release_id": release["release_id"],
                "asset_refs": release["config_snapshot"]["capability_refs"]["asset_refs"],
            },
            "runtime": {
                "content_type": content_type,
                "session_id": session["session_id"],
                "de_stopped": True,
                "resources": sorted(actions),
            },
        }
    finally:
        subprocess.run(
            ["systemctl", "start", DE_SERVICE],
            capture_output=True,
            check=False,
        )
        wait_service(True)
        for grant_id in created_grants:
            call(
                "DELETE",
                args.fg_url + f"/api/v1/cognitive/governance/grants/{grant_id}",
                headers=auth,
            )
        for database in (args.stage_database, args.abc_database):
            with sqlite3.connect(database) as connection:
                connection.execute("DELETE FROM auth_tokens WHERE id=?", (identifier,))
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
