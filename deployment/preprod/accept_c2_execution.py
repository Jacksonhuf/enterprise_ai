#!/usr/bin/env python3
"""Exercise the isolated C2 execution path with temporary pre-production tokens."""

from __future__ import annotations

import argparse
import base64
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import json
import sqlite3
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


ASSET = "62c8b0ca15f840aca61cc627fd7fc2f6"
PRIMARY_TENANT = "3"
PRIMARY_USER = "31290af9-38c0-428e-922e-19906617b07d"
PRIMARY_APPLICATION = "app_ffec80613efdc704d22c0ccd"
PRIMARY_RELEASE = "release_c2_acceptance"
PRIMARY_TURN = "turn_c2_acceptance"
FOREIGN_TENANT = "2"
FOREIGN_USER = "dfd86252-612f-4fa9-84b7-3aed0963a97f"
VISIBLE_TENANT = "1"
VISIBLE_USER = "0ffec731-52c9-4fbc-8783-7637b139ee21"
ONTOP_SERVICE = "cognara-abc-ontop.service"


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
    header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = encode(
        json.dumps(
            {
                "type": "access",
                "tenant_id": int(tenant),
                "user_id": user,
                "iss": "weknora",
                "aud": "cognitive-business",
                "iat": now,
                "exp": now + 600,
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = hmac.new(
        secret.encode(), f"{header}.{claims}".encode(), hashlib.sha256
    ).digest()
    return f"{header}.{claims}.{encode(signature)}"


def delegation(
    signing_key: str,
    tenant: str,
    user: str,
    application: str,
    purpose: str,
) -> str:
    claims = encode(
        json.dumps(
            {
                "tenant_id": tenant,
                "actor_user_id": user,
                "role": "user",
                "scope": "east",
                "groups": ["all-users"],
                "application_id": application,
                "application_release_id": PRIMARY_RELEASE,
                "turn_id": PRIMARY_TURN,
                "audience": "cognitive-business",
                "purpose": purpose,
                "iat": int(time.time()),
                "expires": int(time.time()) + 300,
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = hmac.new(
        signing_key.encode(), claims.encode(), hashlib.sha256
    ).digest()
    return f"{claims}.{encode(signature)}"


def call(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: dict | None = None,
) -> tuple[int, dict]:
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
        with urlopen(request, timeout=15) as response:
            content = response.read()
            status = response.status
    except HTTPError as error:
        content = error.read()
        status = error.code
    except URLError as error:
        raise RuntimeError(f"request failed: {method} {url}: {error.reason}") from error
    try:
        parsed = json.loads(content) if content else {}
    except json.JSONDecodeError:
        parsed = {"raw": content.decode("utf-8", "replace")[:256]}
    return status, parsed


def insert_token(database: Path, token: str, user: str) -> str:
    identifier = "codex-c2-" + uuid4().hex
    expires = (datetime.now(UTC) + timedelta(minutes=10)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    with sqlite3.connect(database, timeout=5) as connection:
        connection.execute(
            """INSERT INTO auth_tokens
               (id, user_id, token, token_type, expires_at, is_revoked)
               VALUES (?, ?, ?, 'access_token', ?, 0)""",
            (identifier, user, token, expires),
        )
    return identifier


def wait_for_ontop(active: bool) -> None:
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weknora-env", type=Path, default=Path("/opt/cognara/weknora.env"))
    parser.add_argument("--database", type=Path, default=Path("/opt/cognara/weknora.db"))
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("/opt/cognara/abc-c2-runtime/manifest.json"),
    )
    parser.add_argument("--a4-url", default="http://127.0.0.1:18082")
    parser.add_argument("--de-url", default="http://127.0.0.1:8034")
    parser.add_argument("--exercise-fault", action="store_true")
    args = parser.parse_args()

    env = read_env(args.weknora_env)
    jwt_secret = env["JWT_SECRET"]
    service_token = env["COGNARA_SERVICE_TOKEN"]
    signing_key = env["COGNARA_SIGNING_KEY"]
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    config_ref = manifest["config"]

    tokens = {
        tenant: access_token(jwt_secret, tenant, user)
        for tenant, user in (
            (VISIBLE_TENANT, VISIBLE_USER),
            (PRIMARY_TENANT, PRIMARY_USER),
            (FOREIGN_TENANT, FOREIGN_USER),
        )
    }
    identifiers = {
        tenant: insert_token(args.database, token, user)
        for (tenant, user), token in zip(
            (
                (VISIBLE_TENANT, VISIBLE_USER),
                (PRIMARY_TENANT, PRIMARY_USER),
                (FOREIGN_TENANT, FOREIGN_USER),
            ),
            tokens.values(),
        )
    }
    service_headers = {
        "Authorization": "Bearer " + service_token,
        "X-Invocation-Purpose": "application_turn",
    }
    primary_delegation = delegation(
        signing_key,
        PRIMARY_TENANT,
        PRIMARY_USER,
        PRIMARY_APPLICATION,
        "application_turn",
    )
    foreign_delegation = delegation(
        signing_key,
        FOREIGN_TENANT,
        FOREIGN_USER,
        "foreign-app",
        "application_turn",
    )
    primary_evidence_delegation = delegation(
        signing_key,
        PRIMARY_TENANT,
        PRIMARY_USER,
        PRIMARY_APPLICATION,
        "evidence_read",
    )
    foreign_evidence_delegation = delegation(
        signing_key,
        FOREIGN_TENANT,
        FOREIGN_USER,
        "foreign-app",
        "evidence_read",
    )
    summary = {"catalog": {}, "execution": {}, "evidence": {}, "revocation": {}}
    try:
        for tenant, expected_visible in (
            (VISIBLE_TENANT, True),
            (PRIMARY_TENANT, True),
            (FOREIGN_TENANT, False),
        ):
            status, body = call(
                "GET",
                args.a4_url + "/api/a4/assets",
                headers={"Authorization": "Bearer " + tokens[tenant]},
            )
            asset_ids = {
                item.get("asset_id") for item in body.get("items", []) if isinstance(item, dict)
            }
            if status != 200 or (ASSET in asset_ids) != expected_visible:
                raise AssertionError(f"catalog isolation failed for tenant {tenant}")
            summary["catalog"][tenant] = {
                "status": status,
                "visible": ASSET in asset_ids,
                "item_count": len(asset_ids),
            }

        status, context = call(
            "GET",
            f"{args.a4_url}/api/a4/assets/{ASSET}/context?level=EXECUTION_CONTEXT&view=CONSUMER",
            headers={"Authorization": "Bearer " + tokens[PRIMARY_TENANT]},
        )
        execution_status = (context.get("execution") or {}).get("status")
        if status != 200 or execution_status != "COMPATIBLE":
            raise AssertionError("primary tenant execution context is not compatible")
        summary["catalog"]["execution_context"] = {
            "status": status,
            "execution_status": execution_status,
        }

        call_id = "accept-c2-" + uuid4().hex
        body = {
            "capability_type": "RELATIONAL_SEMANTIC_QUERY",
            "target": {"asset_id": ASSET},
            "payload": {
                "query_ir": {
                    "config": config_ref,
                    "call_id": call_id,
                    "query": {"object_item": "customer-order", "operation": "COUNT"},
                }
            },
            "execution_options": {"limit": 10, "timeout_ms": 12000},
        }
        execution_headers = {
            **service_headers,
            "X-Delegation-Token": primary_delegation,
            "X-Request-ID": "request-" + uuid4().hex,
            "Idempotency-Key": "accept-key-" + uuid4().hex,
        }
        status, execution = call(
            "POST",
            args.de_url + "/internal/v1/executions",
            headers=execution_headers,
            body=body,
        )
        execution_id = execution.get("execution_id")
        if status != 200 or execution.get("status") != "SUCCESS" or not execution_id:
            error_code = (execution.get("error") or {}).get("code")
            raise AssertionError(
                f"primary execution failed: HTTP {status}, code={error_code}"
            )
        rows = (execution.get("result") or execution.get("data") or {}).get("rows") or []
        if not rows or int(next(iter(rows[0].values()))) != 4:
            raise AssertionError("primary execution did not return the exact COUNT")
        summary["execution"]["primary"] = {
            "status": execution.get("status"),
            "execution_id": execution_id,
            "row_count": len(rows),
        }

        evidence_headers = {
            **service_headers,
            "X-Invocation-Purpose": "evidence_read",
            "X-Delegation-Token": primary_evidence_delegation,
            "X-Request-ID": "request-" + uuid4().hex,
        }
        status, evidence = call(
            "GET",
            f"{args.de_url}/internal/v1/executions/{execution_id}/evidence",
            headers=evidence_headers,
        )
        if status != 200 or not (evidence.get("evidence_id") or evidence.get("execution_id")):
            raise AssertionError(
                f"primary evidence readback failed: HTTP {status}, keys={sorted(evidence)}"
            )
        summary["evidence"]["primary"] = {
            "status": status,
            "evidence_id": evidence.get("evidence_id"),
            "execution_id": evidence.get("execution_id"),
        }

        foreign_headers = {
            **service_headers,
            "X-Delegation-Token": foreign_delegation,
            "X-Request-ID": "request-" + uuid4().hex,
            "Idempotency-Key": "foreign-key-" + uuid4().hex,
        }
        cross_status, _ = call(
            "POST",
            args.de_url + "/internal/v1/executions",
            headers=foreign_headers,
            body=body,
        )
        if cross_status not in (401, 403, 404):
            raise AssertionError("foreign tenant execution was not denied")
        foreign_evidence_headers = {
            **service_headers,
            "X-Invocation-Purpose": "evidence_read",
            "X-Delegation-Token": foreign_evidence_delegation,
            "X-Request-ID": "request-" + uuid4().hex,
        }
        cross_evidence_status, _ = call(
            "GET",
            f"{args.de_url}/internal/v1/executions/{execution_id}/evidence",
            headers=foreign_evidence_headers,
        )
        if cross_evidence_status not in (401, 403, 404):
            raise AssertionError("foreign tenant evidence readback was not denied")
        summary["execution"]["foreign"] = {"status": cross_status}
        summary["evidence"]["foreign"] = {"status": cross_evidence_status}

        with sqlite3.connect(args.database, timeout=5) as connection:
            connection.execute(
                "UPDATE auth_tokens SET is_revoked=1 WHERE id=?",
                (identifiers[PRIMARY_TENANT],),
            )
        revoked_status, _ = call(
            "GET",
            args.a4_url + "/api/a4/assets",
            headers={"Authorization": "Bearer " + tokens[PRIMARY_TENANT]},
        )
        if revoked_status not in (401, 403, 503):
            raise AssertionError(
                f"revoked bearer still accessed A4: HTTP {revoked_status}"
            )
        summary["revocation"] = {"status": revoked_status}

        if args.exercise_fault:
            subprocess.run(["systemctl", "stop", ONTOP_SERVICE], check=True)
            wait_for_ontop(False)
            fault_headers = {
                **service_headers,
                "X-Delegation-Token": primary_delegation,
                "X-Request-ID": "request-" + uuid4().hex,
                "Idempotency-Key": "fault-key-" + uuid4().hex,
            }
            fault_status, fault_body = call(
                "POST",
                args.de_url + "/internal/v1/executions",
                headers=fault_headers,
                body=body,
            )
            if fault_status not in (502, 503, 504):
                raise AssertionError(f"Ontop fault did not fail closed: HTTP {fault_status}")
            summary["fault"] = {
                "status": fault_status,
                "error_code": (fault_body.get("error") or {}).get("code"),
            }
            subprocess.run(["systemctl", "start", ONTOP_SERVICE], check=True)
            wait_for_ontop(True)
            for _ in range(30):
                status, health = call("GET", args.a4_url + "/readyz")
                if status == 200 and health.get("status") == "ready":
                    break
                time.sleep(1)
            else:
                raise AssertionError("A/B/C did not recover after the Ontop fault")
            summary["fault"]["recovered"] = True
    finally:
        if args.exercise_fault:
            subprocess.run(
                ["systemctl", "start", ONTOP_SERVICE],
                capture_output=True,
                check=False,
            )
        with sqlite3.connect(args.database, timeout=5) as connection:
            connection.executemany(
                "DELETE FROM auth_tokens WHERE id=?",
                ((identifier,) for identifier in identifiers.values()),
            )

    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
