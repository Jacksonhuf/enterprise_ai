#!/usr/bin/env python3
"""Exercise the pinned WeKnora host Auth/Session chain against temporary SQLite."""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import socket
import sqlite3
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = ROOT / "backend" / "platform"
JWT_SECRET = "r15-host-smoke-jwt-secret-32-bytes-minimum"
AES_KEY = "0123456789abcdef0123456789abcdef"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request(
    base: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    token: str = "",
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read()
        return err.code, json.loads(raw) if raw else {}


def wait_ready(base: str, process: subprocess.Popen, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("formal host exited before becoming ready")
        try:
            status, body = request(base, "GET", "/health")
            if status == 200 and body.get("status") == "ok":
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.25)
    raise RuntimeError("formal host readiness timed out")


def stop(process: subprocess.Popen | None) -> None:
    if process is None:
        return
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    log = getattr(process, "_cognara_log", None)
    if log is not None:
        log.close()


def start_server(
    binary: Path,
    port: int,
    database: Path,
    log_path: Path,
    fg_fixture: bool = False,
    formal_env: dict[str, str] | None = None,
) -> tuple[subprocess.Popen, str]:
    env = {
        **os.environ,
        "DB_DRIVER": "sqlite",
        "DB_PATH": str(database),
        "RETRIEVE_DRIVER": "sqlite",
        "STORAGE_TYPE": "local",
        "SERVER_HOST": "127.0.0.1",
        "SERVER_PORT": str(port),
        "GIN_MODE": "release",
        "JWT_SECRET": JWT_SECRET,
        "SYSTEM_AES_KEY": AES_KEY,
        "SYSTEM_SIGNING_KEY": AES_KEY,
    }
    if formal_env:
        env.update(formal_env)
    command = [str(binary)]
    if fg_fixture:
        env["COGNARA_R15_FIXTURE_STORE"] = str(database.with_name("fg.json"))
        command.append("-test.run=^TestRunFormalFGSessionFixture$")
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        command,
        cwd=PLATFORM,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    process._cognara_log = log  # type: ignore[attr-defined]
    base = f"http://127.0.0.1:{port}"
    try:
        wait_ready(base, process, 30)
    except Exception:
        stop(process)
        raise
    route_match = re.search(
        r"\[gin\] registered (\d+) routes",
        log_path.read_text(encoding="utf-8"),
    )
    if route_match is None or int(route_match.group(1)) <= 0:
        stop(process)
        raise RuntimeError("formal host did not report a positive mounted route count")
    return process, base


def login(base: str, email: str, password: str) -> str:
    status, body = request(
        base,
        "POST",
        "/api/v1/auth/login",
        {"email": email, "password": password},
    )
    token = body.get("token")
    if status != 200 or not isinstance(token, str) or not token:
        raise RuntimeError(f"login returned HTTP {status}")
    return token


def register_and_login(
    base: str,
    username: str,
    email: str,
    password: str,
) -> str:
    status, _ = request(
        base,
        "POST",
        "/api/v1/auth/register",
        {"username": username, "email": email, "password": password},
    )
    if status != 201:
        raise RuntimeError(f"register returned HTTP {status}")
    return login(base, email, password)


def check_native_only_session_guards(base: str, token: str, session_id: str) -> None:
    native_only_routes = (
        ("POST", f"/api/v1/knowledge-chat/{session_id}", {"query": "smoke"}),
        ("DELETE", f"/api/v1/sessions/{session_id}", None),
        ("DELETE", f"/api/v1/sessions/{session_id}/messages", None),
        ("GET", f"/api/v1/sessions/{session_id}/host-approval-mode", None),
        ("PUT", f"/api/v1/sessions/{session_id}/host-approval-mode", {"mode": "always"}),
        ("POST", f"/api/v1/sessions/{session_id}/fork", {}),
        ("POST", f"/api/v1/sessions/{session_id}/rewind", {}),
        ("POST", f"/api/v1/sessions/{session_id}/pin", {}),
        ("DELETE", f"/api/v1/sessions/{session_id}/pin", None),
        ("DELETE", f"/api/v1/messages/{session_id}/msg-1", None),
    )
    for method, path, body in native_only_routes:
        status, payload = request(base, method, path, body, token)
        if status != 503 or (payload.get("error") or {}).get("code") != 1008:
            raise RuntimeError(
                f"native-only route {method} {path} did not reject cognitive session: HTTP {status} {payload}"
            )


def check_unconfigured_application_routes(base: str, token: str) -> None:
    session_id = "session_" + uuid.uuid4().hex[:24]
    routes = (
        ("GET", "/api/v1/cognitive/me", None),
        ("GET", "/api/v1/cognitive/apps", None),
        ("GET", "/api/v1/sessions?app_id=r15-smoke", None),
        ("POST", "/api/v1/cognitive/apps/r15-smoke/sessions", {}),
        ("GET", f"/api/v1/sessions/{session_id}", None),
        ("PUT", f"/api/v1/sessions/{session_id}", {"title": "smoke"}),
        ("GET", f"/api/v1/messages/{session_id}/load", None),
        ("POST", f"/api/v1/agent-chat/{session_id}", {"query": "smoke"}),
        ("POST", f"/api/v1/knowledge-chat/{session_id}", {"query": "smoke"}),
        ("GET", f"/api/v1/sessions/continue-stream/{session_id}", None),
        ("POST", f"/api/v1/sessions/{session_id}/stop", {}),
        ("POST", f"/api/v1/sessions/{session_id}/recover", {}),
        ("POST", f"/api/v1/sessions/{session_id}/tool-executions/lookup", {}),
    )
    for method, path, body in routes:
        status, _ = request(base, method, path, body)
        if status != 401:
            raise RuntimeError(f"unauthenticated {method} {path} returned HTTP {status}, want 401")
        status, payload = request(base, method, path, body, token)
        if status != 503 or (payload.get("error") or {}).get("code") != 1008:
            raise RuntimeError(f"unconfigured {method} {path} returned HTTP {status}, want 503")
    check_native_only_session_guards(base, token, session_id)


def check_configured_application_routes(base: str, owner: str, other: str) -> str:
    status, me = request(base, "GET", "/api/v1/cognitive/me", token=owner)
    if status != 200 or not me.get("actor_user_id"):
        raise RuntimeError(f"F/G /cognitive/me returned HTTP {status}: {me}")
    status, apps_payload = request(base, "GET", "/api/v1/cognitive/apps", token=owner)
    if status != 200 or not isinstance(apps_payload.get("items"), list):
        raise RuntimeError(f"F/G /cognitive/apps returned HTTP {status}: {apps_payload}")

    app_id = "channel-replenishment"
    status, session = request(base, "POST", f"/api/v1/cognitive/apps/{app_id}/sessions",
                              {"title": "F/G host smoke"}, owner)
    session_id = session.get("session_id")
    if status != 200 or not isinstance(session_id, str) or not session_id.startswith("session_"):
        raise RuntimeError(f"F/G create returned HTTP {status} or an invalid session ID")
    path = f"/api/v1/sessions/{session_id}"
    for token, expected in (("", 401), (other, 404), (owner, 200)):
        status, _ = request(base, "GET", path, token=token)
        if status != expected:
            raise RuntimeError(f"F/G session ownership returned HTTP {status}, want {expected}")
    unknown_id = "session_" + "0" * 24
    status, _ = request(base, "GET", f"/api/v1/sessions/{unknown_id}", token=owner)
    if status != 404:
        raise RuntimeError(f"unknown cognitive session returned HTTP {status}, want 404")
    check_native_only_session_guards(base, owner, session_id)
    for token, should_see in ((owner, True), (other, False)):
        status, body = request(base, "GET", f"/api/v1/sessions?app_id={app_id}", token=token)
        visible = any(row.get("session_id") == session_id for row in body.get("items", []))
        if status != 200 or visible != should_see:
            raise RuntimeError("F/G application history had unexpected session visibility")
    chat = urllib.request.Request(
        base + f"/api/v1/agent-chat/{session_id}",
        data=json.dumps({"query": "SO1002需求增加到350后，有多少物料缺口？"}).encode("utf-8"),
        headers={"Authorization": "Bearer " + owner, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(chat, timeout=20) as response:
        stream = response.read()
        if response.headers.get_content_type() != "text/event-stream" or not all(
            value in stream for value in (b"276.6", b"336.6")
        ):
            raise RuntimeError("F/G chat stream did not contain the expected fixture result")
    check_application_messages(base, owner, session_id)
    status, _ = request(base, "GET", f"/api/v1/messages/{session_id}/load", token=other)
    if status != 404:
        raise RuntimeError(f"cross-user F/G message load returned HTTP {status}, want 404")
    return session_id


def run_revocation_migrator(
    migrator: Path | None,
    sqlite_path: Path,
    mode: str,
) -> subprocess.CompletedProcess[str]:
    if migrator is not None:
        cmd = [str(migrator), "--driver", "sqlite", "--sqlite-path", str(sqlite_path), mode]
    else:
        cmd = [
            "go",
            "run",
            "-tags=nomsgpack",
            "./cmd/cognara-migrate-revocations",
            "--driver",
            "sqlite",
            "--sqlite-path",
            str(sqlite_path),
            mode,
        ]
    return subprocess.run(cmd, cwd=PLATFORM, capture_output=True, text=True, timeout=60)


def check_formal_env_fail_closed_startup(
    binary: Path,
    temp: Path,
    migrator: Path | None,
) -> None:
    env = {
        **os.environ,
        "DB_DRIVER": "sqlite",
        "DB_PATH": str(temp / "fail-closed.db"),
        "RETRIEVE_DRIVER": "sqlite",
        "STORAGE_TYPE": "local",
        "SERVER_HOST": "127.0.0.1",
        "SERVER_PORT": str(free_port()),
        "GIN_MODE": "release",
        "JWT_SECRET": JWT_SECRET,
        "SYSTEM_AES_KEY": AES_KEY,
        "SYSTEM_SIGNING_KEY": AES_KEY,
        "COGNARA_FORMAL_ENABLED": "true",
        "COGNARA_STORE_DRIVER": "sqlite",
        "COGNARA_STORE_PATH": str(temp / "fail-closed-fg.sqlite"),
        "COGNARA_COGNITIVE_URL": "http://127.0.0.1:18081",
        "COGNARA_SERVICE_TOKEN": "r15-formal-svc-token",
        "COGNARA_SIGNING_KEY": "short",
    }
    proc = subprocess.run(
        [str(binary)],
        cwd=PLATFORM,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode == 0:
        raise RuntimeError("formal host unexpectedly started with invalid COGNARA_SIGNING_KEY")
    bad_dir_env = {
        **env,
        "COGNARA_SIGNING_KEY": "r15-formal-env-signing-key-32bytes",
        "COGNARA_IDENTITY_DIR_URL": "http://insecure.corp.example/dir",
    }
    proc2 = subprocess.run(
        [str(binary)],
        cwd=PLATFORM,
        env=bad_dir_env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc2.returncode == 0:
        raise RuntimeError("formal host unexpectedly started with insecure http COGNARA_IDENTITY_DIR_URL")

    # Valid formal config against an unmigrated SQLite DB must fail closed AND must not run DDL.
    unmigrated_db = temp / "unmigrated-fg.sqlite"
    unmigrated_env = {
        **env,
        "COGNARA_STORE_PATH": str(unmigrated_db),
        "COGNARA_SIGNING_KEY": "r15-formal-env-signing-key-32bytes",
    }
    proc3 = subprocess.run(
        [str(binary)],
        cwd=PLATFORM,
        env=unmigrated_env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc3.returncode == 0:
        raise RuntimeError("formal host unexpectedly started against unmigrated revocation schema")
    if unmigrated_db.exists():
        with sqlite3.connect(str(unmigrated_db)) as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='cognara_fg_revocations'"
            ).fetchone()
            if row and row[0] != 0:
                raise RuntimeError("formal host startup unexpectedly auto-created cognara_fg_revocations")
    check_unmigrated = run_revocation_migrator(migrator, unmigrated_db, "--check")
    if check_unmigrated.returncode == 0:
        raise RuntimeError("cognara-migrate-revocations --check unexpectedly passed on unmigrated DB")


def sign_delegation_token(
    tenant_id: str,
    user_id: str,
    role: str,
    scope: str,
    app_id: str,
    signing_key: str,
) -> str:
    now = int(time.time()) - 2
    payload = {
        "tenant_id": tenant_id,
        "actor_user_id": user_id,
        "name": "R15 Owner",
        "role": role,
        "scope": scope,
        "application_id": app_id,
        "audience": "cognitive-business",
        "purpose": "execution",
        "iat": now,
        "expires": now + 300,
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    sig = base64.urlsafe_b64encode(
        hmac.new(signing_key.encode("utf-8"), encoded.encode("utf-8"), hashlib.sha256).digest()
    ).rstrip(b"=").decode("ascii")
    return f"{encoded}.{sig}"


def introspect_delegation(internal_base: str, service_token: str, delegation: str) -> bool:
    req = urllib.request.Request(
        f"{internal_base}/internal/v1/identity/introspect",
        data=json.dumps({"audience": "cognitive-business", "purpose": "execution"}).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {service_token}",
            "X-Delegation-Token": delegation,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError(f"introspect returned HTTP {resp.status}")
        body = json.loads(resp.read().decode("utf-8"))
        return bool(body.get("active"))


def check_formal_env_application_routes(
    base: str,
    internal_base: str,
    service_token: str,
    prev_signing_key: str,
    owner: str,
    other: str,
) -> tuple[str, str]:
    status, auth_mode = request(base, "GET", "/api/v1/cognitive/auth-mode", token=owner)
    if (
        status != 200
        or auth_mode.get("auth_mode") != "shared_sso"
        or auth_mode.get("demo_identities_enabled") is not False
        or auth_mode.get("provider_name") != "WeKnora 租户成员目录"
    ):
        raise RuntimeError(f"formal-env /cognitive/auth-mode returned HTTP {status}: {auth_mode}")
    status, me = request(base, "GET", "/api/v1/cognitive/me", token=owner)
    if status != 200 or not me.get("actor_user_id") or not me.get("tenant_id"):
        raise RuntimeError(f"formal-env /cognitive/me returned HTTP {status}: {me}")
    owner_user_id = me["actor_user_id"]
    status, other_me = request(base, "GET", "/api/v1/cognitive/me", token=other)
    if status != 200 or not other_me.get("actor_user_id") or other_me.get("tenant_id") == me.get("tenant_id"):
        raise RuntimeError(f"formal-env other /cognitive/me returned HTTP {status}: {other_me}")
    other_user_id = other_me["actor_user_id"]
    status, runtime_status = request(base, "GET", "/api/v1/cognitive/runtime-status", token=owner)
    if status != 200 or not isinstance(runtime_status, dict):
        raise RuntimeError(f"formal-env /cognitive/runtime-status returned HTTP {status}: {runtime_status}")
    status, apps_payload = request(base, "GET", "/api/v1/cognitive/apps", token=owner)
    if status != 200 or not isinstance(apps_payload.get("items"), list):
        raise RuntimeError(f"formal-env /cognitive/apps returned HTTP {status}: {apps_payload}")

    # Dedicated internal callback listener enforces service bearer authentication.
    status, _ = request(internal_base, "GET", "/internal/v1/outbox-metrics")
    if status != 401:
        raise RuntimeError(f"unauthenticated internal callback returned HTTP {status}, want 401")
    status, metrics = request(internal_base, "GET", "/internal/v1/outbox-metrics", token=service_token)
    if status != 200 or "outbox_delivered" not in metrics:
        raise RuntimeError(f"authenticated internal callback returned HTTP {status}: {metrics}")

    # Owner is the WeKnora tenant owner (mapped to F/G admin), so creating an
    # application and querying governance through /api/v1/cognitive/* works end-to-end.
    if me.get("role") != "admin":
        raise RuntimeError(f"formal-env tenant owner role = {me.get('role')!r}, want 'admin'")
    status, gov = request(base, "GET", "/api/v1/cognitive/governance/audit", token=owner)
    if status != 200 or not isinstance(gov, dict):
        raise RuntimeError(f"formal-env governance audit returned HTTP {status}: {gov}")

    # R10+R15: WeKnora host directory lists only current-tenant real users and host role groups.
    status, users_payload = request(base, "GET", "/api/v1/cognitive/governance/users", token=owner)
    user_ids = {item.get("id") for item in (users_payload.get("items") or []) if isinstance(item, dict)}
    if status != 200 or owner_user_id not in user_ids or other_user_id in user_ids:
        raise RuntimeError(f"formal-env governance users isolation failed HTTP {status}: {users_payload}")
    status, groups_payload = request(base, "GET", "/api/v1/cognitive/governance/groups", token=owner)
    group_ids = {item.get("id") for item in (groups_payload.get("items") or []) if isinstance(item, dict)}
    if status != 200 or "tenant-members" not in group_ids or "tenant-admins" not in group_ids or "all-users" in group_ids:
        raise RuntimeError(f"formal-env governance groups unexpected HTTP {status}: {groups_payload}")

    status, created_app = request(
        base,
        "POST",
        "/api/v1/cognitive/apps",
        {"creation_mode": "BLANK", "name": "R15 Formal Host App", "description": "Formal DI wiring smoke"},
        owner,
    )
    app_id = created_app.get("app_id")
    if status != 200 or not isinstance(app_id, str) or not app_id:
        raise RuntimeError(f"formal-env create app returned HTTP {status}: {created_app}")

    # Governance grants reject demo subjects ("all-users") and accept real WeKnora host groups.
    status, _ = request(
        base,
        "POST",
        "/api/v1/cognitive/governance/grants",
        {
            "subject_type": "GROUP",
            "subject_id": "all-users",
            "resource_type": "APPLICATION",
            "resource_id": app_id,
            "action": "application.use",
            "scope": "east",
        },
        owner,
    )
    if status != 400:
        raise RuntimeError(f"formal-env demo group grant returned HTTP {status}, want 400")
    status, grant_resp = request(
        base,
        "POST",
        "/api/v1/cognitive/governance/grants",
        {
            "subject_type": "GROUP",
            "subject_id": "tenant-members",
            "resource_type": "APPLICATION",
            "resource_id": app_id,
            "action": "application.use",
            "scope": "east",
        },
        owner,
    )
    if status != 200 or not grant_resp.get("grant_id"):
        raise RuntimeError(f"formal-env host group grant returned HTTP {status}: {grant_resp}")

    # Cross-tenant isolation: other user registered in a separate WeKnora tenant cannot read owner's app.
    for token, expected in (("", 401), (other, 404), (owner, 200)):
        status, _ = request(base, "GET", f"/api/v1/cognitive/apps/{app_id}", token=token)
        if status != expected:
            raise RuntimeError(f"formal-env app tenant isolation returned HTTP {status}, want {expected}")

    unknown_id = "session_" + "f" * 24
    status, _ = request(base, "GET", f"/api/v1/sessions/{unknown_id}", token=owner)
    if status != 404:
        raise RuntimeError(f"formal-env unknown cognitive session returned HTTP {status}, want 404")
    check_native_only_session_guards(base, owner, unknown_id)

    # R09+R10+R15: delegation signed with COGNARA_PREVIOUS_SIGNING_KEYS is active
    # before logout, immediately revoked by POST /api/v1/cognitive/logout, and
    # remains revoked after server restart (verified on server-2 via shared SQL).
    delegation = sign_delegation_token(
        str(me["tenant_id"]),
        owner_user_id,
        "admin",
        "east",
        app_id,
        prev_signing_key,
    )
    if not introspect_delegation(internal_base, service_token, delegation):
        raise RuntimeError("formal-env previous-key delegation was not active before logout")

    # Logout revokes subject delegation tokens via wired RevocationChecker.
    status, logout_resp = request(base, "POST", "/api/v1/cognitive/logout", {}, owner)
    if status != 200 or logout_resp.get("logged_out") is not True or logout_resp.get("revoked") is not True:
        raise RuntimeError(f"formal-env logout returned HTTP {status}: {logout_resp}")
    if introspect_delegation(internal_base, service_token, delegation):
        raise RuntimeError("formal-env delegation remained active immediately after logout")

    status, _ = request(base, "GET", "/api/v1/cognitive/me", token=owner)
    if status != 401:
        raise RuntimeError(f"logged-out WeKnora token returned HTTP {status}, want 401")
    status, _ = request(base, "GET", "/api/v1/cognitive/me", token=other)
    if status != 200:
        raise RuntimeError(f"other WeKnora session returned HTTP {status}, want 200")
    return app_id, delegation


def check_application_messages(base: str, owner: str, session_id: str) -> None:
    status, body = request(base, "GET", f"/api/v1/messages/{session_id}/load", token=owner)
    messages = body.get("data")
    if status != 200 or not isinstance(messages, list) or len(messages) != 2:
        raise RuntimeError(f"F/G message persistence returned HTTP {status} or an unexpected message count")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("server", help="built pinned WeKnora cmd/server binary")
    parser.add_argument("--fg-fixture", action="store_true",
                        help="run a cmd/server Go test binary with the isolated F/G provider")
    parser.add_argument("--formal-env", action="store_true",
                        help="run the real cmd/server binary with COGNARA_FORMAL_ENABLED=true")
    parser.add_argument("--revocation-migrator", default="",
                        help="optional built cognara-migrate-revocations binary for --formal-env")
    args = parser.parse_args()
    if args.fg_fixture and args.formal_env:
        raise SystemExit("--fg-fixture and --formal-env are mutually exclusive")
    binary = Path(args.server).resolve()
    if not binary.is_file():
        raise SystemExit(f"server binary does not exist: {binary}")
    migrator: Path | None = None
    if args.revocation_migrator:
        migrator = Path(args.revocation_migrator).resolve()
        if not migrator.is_file():
            raise SystemExit(f"revocation migrator binary does not exist: {migrator}")

    marker = uuid.uuid4().hex[:8]
    password = "R15Strong!234"
    title = f"R15 persistence {marker}"
    updated_title = title + " updated"
    process: subprocess.Popen | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="cognara-host-session-") as temporary:
            temp = Path(temporary)
            database = temp / "weknora.db"
            port = free_port()
            formal_env: dict[str, str] | None = None
            internal_base = ""
            service_token = "r15-formal-env-service-token"
            if args.formal_env:
                check_formal_env_fail_closed_startup(binary, temp, migrator)
                fg_db = temp / "fg-formal.sqlite"
                apply_res = run_revocation_migrator(migrator, fg_db, "--apply")
                if apply_res.returncode != 0:
                    raise RuntimeError(
                        f"explicit revocation migration failed (rc={apply_res.returncode}): "
                        f"{apply_res.stdout} {apply_res.stderr}"
                    )
                check_res = run_revocation_migrator(migrator, fg_db, "--check")
                if check_res.returncode != 0:
                    raise RuntimeError(
                        f"revocation schema --check failed after --apply (rc={check_res.returncode}): "
                        f"{check_res.stdout} {check_res.stderr}"
                    )
                internal_port = free_port()
                internal_base = f"http://127.0.0.1:{internal_port}"
                formal_env = {
                    "COGNARA_FORMAL_ENABLED": "true",
                    "COGNARA_STORE_DRIVER": "sqlite",
                    "COGNARA_STORE_PATH": str(fg_db),
                    "COGNARA_COGNITIVE_URL": "http://127.0.0.1:18081",
                    "COGNARA_SERVICE_TOKEN": service_token,
                    "COGNARA_SIGNING_KEY": "r15-formal-env-signing-key-32bytes",
                    "COGNARA_PREVIOUS_SIGNING_KEYS": "r15-formal-env-prev-signing-key-32b",
                    "COGNARA_INTERNAL_LISTEN_ADDR": f"127.0.0.1:{internal_port}",
                    "COGNARA_OUTBOX_DELIVERY": "true",
                }
            process, base = start_server(
                binary, port, database, temp / "server-1.log", args.fg_fixture, formal_env
            )
            owner_token = register_and_login(
                base,
                "r15-owner-" + marker,
                f"r15-owner-{marker}@example.com",
                password,
            )
            other_token = register_and_login(
                base,
                "r15-other-" + marker,
                f"r15-other-{marker}@example.com",
                password,
            )
            application_session_id = ""
            logged_out_token = ""
            revoked_delegation = ""
            if args.fg_fixture:
                application_session_id = check_configured_application_routes(base, owner_token, other_token)
            elif args.formal_env:
                application_session_id, revoked_delegation = check_formal_env_application_routes(
                    base,
                    internal_base,
                    service_token,
                    formal_env["COGNARA_PREVIOUS_SIGNING_KEYS"],
                    owner_token,
                    other_token,
                )
                logged_out_token = owner_token
                owner_token = login(base, f"r15-owner-{marker}@example.com", password)
                if owner_token == logged_out_token:
                    raise RuntimeError("a new WeKnora login reused the revoked token")
            else:
                check_unconfigured_application_routes(base, owner_token)
            status, body = request(
                base,
                "POST",
                "/api/v1/sessions",
                {"title": title},
                owner_token,
            )
            session_id = (body.get("data") or {}).get("id")
            if status != 201 or not isinstance(session_id, str) or not session_id:
                raise RuntimeError(f"create session returned HTTP {status}")
            status, body = request(
                base,
                "PUT",
                f"/api/v1/sessions/{session_id}",
                {"title": updated_title},
                owner_token,
            )
            if status != 200:
                raise RuntimeError(f"update session returned HTTP {status}")
            status, body = request(
                base,
                "GET",
                f"/api/v1/sessions/{session_id}",
                token=owner_token,
            )
            current_title = (body.get("data") or {}).get("title") or body.get("title")
            if status != 200 or current_title != updated_title:
                raise RuntimeError("updated Session title was not returned")
            status, body = request(
                base,
                "GET",
                "/api/v1/sessions?limit=20",
                token=owner_token,
            )
            if status != 200 or session_id not in json.dumps(body):
                raise RuntimeError("owner session list did not contain the created session")
            status, body = request(
                base,
                "GET",
                f"/api/v1/messages/{session_id}/load",
                token=owner_token,
            )
            if status != 200 or body.get("data") != []:
                raise RuntimeError("owner message load did not return an empty list")
            status, _ = request(
                base,
                "GET",
                f"/api/v1/sessions/{session_id}",
                token=other_token,
            )
            if status != 404:
                raise RuntimeError(f"cross-user read returned HTTP {status}, want 404")
            status, body = request(
                base,
                "GET",
                "/api/v1/sessions?limit=20",
                token=other_token,
            )
            if status != 200 or session_id in json.dumps(body):
                raise RuntimeError("other user can see the owner's session")
            status, _ = request(
                base,
                "GET",
                f"/api/v1/messages/{session_id}/load",
                token=other_token,
            )
            if status != 404:
                raise RuntimeError(f"cross-user message load returned HTTP {status}, want 404")
            stop(process)
            process = None

            process, base = start_server(
                binary, port, database, temp / "server-2.log", args.fg_fixture, formal_env
            )
            if logged_out_token:
                status, _ = request(base, "GET", "/api/v1/cognitive/me", token=logged_out_token)
                if status != 401:
                    raise RuntimeError(f"logged-out token after restart returned HTTP {status}, want 401")
            owner_token = login(
                base,
                f"r15-owner-{marker}@example.com",
                password,
            )
            if args.fg_fixture:
                check_application_messages(base, owner_token, application_session_id)
            elif args.formal_env:
                status, fg_restored = request(
                    base,
                    "GET",
                    f"/api/v1/cognitive/apps/{application_session_id}",
                    token=owner_token,
                )
                restored_id = fg_restored.get("app_id")
                if status != 200 or restored_id != application_session_id:
                    raise RuntimeError(
                        f"formal-env F/G application did not survive restart: HTTP {status} {fg_restored}"
                    )
                if introspect_delegation(internal_base, service_token, revoked_delegation):
                    raise RuntimeError(
                        "formal-env revoked delegation became active again after cmd/server restart"
                    )
            status, body = request(
                base,
                "GET",
                f"/api/v1/sessions/{session_id}",
                token=owner_token,
            )
            restored_title = (body.get("data") or {}).get("title") or body.get("title")
            if status != 200 or restored_title != updated_title:
                raise RuntimeError(
                    f"restart read returned HTTP {status} with unexpected title"
                )
            status, _ = request(
                base,
                "DELETE",
                f"/api/v1/sessions/{session_id}",
                token=other_token,
            )
            if status != 404:
                raise RuntimeError(f"cross-user delete returned HTTP {status}, want 404")
            status, _ = request(
                base,
                "GET",
                f"/api/v1/sessions/{session_id}",
                token=owner_token,
            )
            if status != 200:
                raise RuntimeError("cross-user delete damaged the owner session")
            status, _ = request(
                base,
                "DELETE",
                f"/api/v1/sessions/{session_id}",
                token=owner_token,
            )
            if status not in (200, 204):
                raise RuntimeError(f"delete session returned HTTP {status}")
            status, _ = request(
                base,
                "GET",
                f"/api/v1/sessions/{session_id}",
                token=owner_token,
            )
            if status != 404:
                raise RuntimeError(f"deleted session read returned HTTP {status}, want 404")
            stop(process)
            process = None

            process, base = start_server(
                binary, port, database, temp / "server-3.log", args.fg_fixture, formal_env
            )
            owner_token = login(
                base,
                f"r15-owner-{marker}@example.com",
                password,
            )
            status, _ = request(
                base,
                "GET",
                f"/api/v1/sessions/{session_id}",
                token=owner_token,
            )
            if status != 404:
                raise RuntimeError(
                    f"deleted session was restored after restart with HTTP {status}"
                )
    finally:
        stop(process)

    print("OK: formal host Auth/Session restart persistence and ownership passed")
    if args.fg_fixture:
        print("OK: injected F/G session ownership, SSE, and restart persistence passed")
    if args.formal_env:
        print("OK: real cmd/server COGNARA_FORMAL_ENABLED=true wiring, /cognitive/*, internal callback, and SQLite restart passed")
        print("OK: F/G logout revokes WeKnora login across restart; other tenant and new login remain active")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
