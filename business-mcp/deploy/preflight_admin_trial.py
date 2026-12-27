"""Read-only loopback trial: check signed identity binding, then reconcile one fact."""

import argparse
from datetime import datetime
import os
from pathlib import Path
import stat
import time
import uuid

import httpx

from business_mcp.mcp_broker import Broker, BusinessToolError
from business_mcp.mcp_server import strict_json
from smoke_http import check_order_fact


TOOLS = {"describe_relational_queries", "query_relational_facts"}
PURPOSES = ("application_configuration", "application_turn")
DE_CANDIDATE_PORTS = (18035, 18036)


def check_target(config, *, de_port, fg_port, release):
    if (de_port not in DE_CANDIDATE_PORTS or not 1 <= fg_port <= 65535
            or config["de_url"] != f"http://127.0.0.1:{de_port}"
            or config["abc_url"] != "http://127.0.0.1:18082" or config["release_id"] != release
            or not config["turn_id"] or set(config["tools"]) != TOOLS):
        raise ValueError("Expected the loopback read-only candidate configuration")


def check_identity(broker, fg_port, expected, *, post=httpx.post):
    for purpose in PURPOSES:
        response = post(
            f"http://127.0.0.1:{fg_port}/internal/v1/identity/introspect",
            json={"audience": "cognitive-business", "purpose": purpose},
            headers={"Authorization": "Bearer " + broker.service_token,
                     "X-Delegation-Token": broker.delegations[purpose],
                     "X-Request-ID": "mcp_trial_" + uuid.uuid4().hex},
            timeout=8, trust_env=False, follow_redirects=False,
        )
        response.raise_for_status()
        body = response.json()
        principal = body.get("principal_context") or {}
        if body.get("active") is not True or any(principal.get(k) != v for k, v in expected.items()):
            raise ValueError("Signed trial identity does not match the approved scope")
        expiry = datetime.fromisoformat(principal["expires_at"].replace("Z", "+00:00"))
        if expiry.utcoffset() is None or expiry.timestamp() < broker.expires_at or expiry.timestamp() <= time.time():
            raise ValueError("Trial config would outlive a signed delegation")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    cli.add_argument("--fg-port", type=int, default=18081)
    cli.add_argument("--de-port", type=int, choices=DE_CANDIDATE_PORTS, default=18035,
                     help="Select the expected isolated D/E candidate; must match the private config")
    cli.add_argument("--tenant", required=True)
    cli.add_argument("--actor", required=True)
    cli.add_argument("--application", required=True)
    cli.add_argument("--release", required=True)
    cli.add_argument("--order-fact", nargs=3, metavar=("ASSET", "SUBJECT_IRI", "SOURCE_QUANTITY"), required=True)
    args = cli.parse_args()
    try:
        with args.config.open(encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > 262144:
                raise ValueError("Expected a bounded private configuration file")
            config = strict_json(stream.read())
        check_target(config, de_port=args.de_port, fg_port=args.fg_port, release=args.release)
        broker = Broker(config)
        check_identity(broker, args.fg_port, {"tenant_id": args.tenant, "actor_user_id": args.actor,
                       "application_id": args.application, "application_release_id": args.release,
                       "turn_id": broker.turn_id, "audience": "cognitive-business", "mode": "ON_BEHALF_OF_USER"})
        print("PASS: both delegations match the expected actor, tenant, application, release and turn")
        check_order_fact(broker.call, *args.order_fact)
    except (BusinessToolError, httpx.HTTPError, AttributeError, KeyError, OSError, TypeError, ValueError):
        raise SystemExit("Trial preflight failed; check approved identity, private config and data binding. No service executed.") from None


if __name__ == "__main__":
    main()
