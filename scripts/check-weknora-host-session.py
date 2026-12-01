#!/usr/bin/env python3
"""Exercise the pinned WeKnora host Auth/Session chain against temporary SQLite."""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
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


def check_unconfigured_application_routes(base: str, token: str) -> None:
    session_id = "session_" + uuid.uuid4().hex[:24]
    routes = (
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


def check_configured_application_routes(base: str, owner: str, other: str) -> str:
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
    args = parser.parse_args()
    binary = Path(args.server).resolve()
    if not binary.is_file():
        raise SystemExit(f"server binary does not exist: {binary}")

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
            process, base = start_server(binary, port, database, temp / "server-1.log", args.fg_fixture)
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
            if args.fg_fixture:
                application_session_id = check_configured_application_routes(base, owner_token, other_token)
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

            process, base = start_server(binary, port, database, temp / "server-2.log", args.fg_fixture)
            owner_token = login(
                base,
                f"r15-owner-{marker}@example.com",
                password,
            )
            if args.fg_fixture:
                check_application_messages(base, owner_token, application_session_id)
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

            process, base = start_server(binary, port, database, temp / "server-3.log", args.fg_fixture)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
