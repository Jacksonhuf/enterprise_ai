"""Operator entry point for the existing WSL demo stack; never launched by a client."""

import argparse
import os
import secrets
import stat
import time
from pathlib import Path

import httpx

from .mcp_broker import Broker, PURPOSES, serve
from .mcp_query_catalog import aggregate_query_catalog
from .mcp_server import strict_json


PORT = 18770


def read_grant(path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077):
            raise ValueError("The operator grant must be a private, operator-owned file")
        return strict_json(stream.read())


def demo_broker(grant, client_token):
    application_id = grant["application_id"]
    release = grant["release_id"]
    expires = grant["expires_at"]
    if type(expires) is not int or not time.time() < expires <= time.time() + 3600:
        raise ValueError("Invalid or expired operator grant")
    with httpx.Client(base_url="http://127.0.0.1:8080", trust_env=False, timeout=5) as client:
        app = client.get(f"/api/v1/cognitive/apps/{application_id}",
                         headers={"Authorization": "Bearer " + grant["application_token"]}
                         ).raise_for_status().json()
    if not release or app.get("app_id") != application_id or app.get("current_release_id") != release:
        raise ValueError("The operator grant must match the active application release")
    snapshot = next(row for row in app["releases"] if row["release_id"] == release)
    refs = snapshot["config_snapshot"]["capability_refs"]
    assets = {row["asset_id"] for row in refs["asset_refs"]}
    if ("query_manifest" in grant) == ("query_manifests" in grant):
        raise ValueError("Use one query manifest setting")
    manifests = grant["query_manifests"] if "query_manifests" in grant else [grant["query_manifest"]]
    catalog = aggregate_query_catalog(manifests, tenant=grant["tenant_id"],
                                      user=grant["user_id"], application=application_id, assets=assets)
    return Broker(dict(de_url="http://127.0.0.1:8034", abc_url="http://127.0.0.1:18082",
                       service_token=grant["service_token"], client_token=client_token,
                       expires_at=expires, release_id=release, turn_id=grant["turn_id"],
                       delegations=grant["delegations"], tools=list(PURPOSES),
                       query_catalog=catalog, service_refs=refs["service_refs"], graph_asset_ids=assets))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grant-file", type=Path, required=True)
    parser.add_argument("--client-user", required=True)
    args = parser.parse_args()
    if os.name != "posix" or os.geteuid() != 0:
        parser.error("Start this process as the local demo operator")
    import pwd

    user = pwd.getpwnam(args.client_user)
    if not user.pw_uid:
        parser.error("Choose a non-root client user")

    token = secrets.token_urlsafe(32)
    try:
        broker = demo_broker(read_grant(args.grant_file), token)
    except (httpx.HTTPError, OSError, KeyError, StopIteration, TypeError, ValueError):
        raise SystemExit("Unable to validate the operator grant and active release") from None

    # Keep the file in a root-owned directory. Only the client user can read it.
    directory = Path("/run/cognara-business-mcp")
    directory.mkdir(mode=0o711, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise SystemExit("Unsafe local broker credential directory")
    token_file = directory / f"client-{user.pw_uid}"
    with serve(broker, PORT) as server:
        temporary = directory / (".token-" + secrets.token_hex(12))
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="ascii") as stream:
                stream.write(token + "\n")
                os.fchown(stream.fileno(), user.pw_uid, user.pw_gid)
            temporary.replace(token_file)
        finally:
            temporary.unlink(missing_ok=True)
        try:
            print(f"Local MCP broker ready on 127.0.0.1:{PORT}; client token file: {token_file}", flush=True)
            server.timeout = 1
            while time.time() < broker.expires_at:
                server.handle_request()
        finally:
            token_file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
