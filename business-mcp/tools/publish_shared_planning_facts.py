"""Append the two approved read-only planning assets to the current local shared app."""

import argparse
from copy import deepcopy
import json

from publish_shared_demo_app import (
    ADMIN, APP_ID, APP_PATH, BUILDER, FG, REFS, SERVICE, TEMP_PUBLISHER, USER, ensure_grant,
    exact_grants, grant_payload, matches, require_user_not_manager, verify_identities,
)
from publish_shared_inbound import ASSET as INBOUND


ASSETS = ("e6fef189117f4e9985d15d066d84b3db", "2b783c735856419d98b9efbc2190c2c2")
ASSET_READ = lambda asset: grant_payload("APPLICATION", APP_ID, "ASSET", asset, "asset.context.read")


def publish(fg, expected_release, apply=False):
    verify_identities(fg)
    require_user_not_manager(fg)
    original = exact_grants(fg, extra=(ASSET_READ(INBOUND),))
    if not any(matches(row, ASSET_READ(INBOUND)) for row in original):
        raise ValueError("Current inbound consumer grant is missing")
    current = fg.call("GET", APP_PATH, BUILDER)
    if current["app_id"] != APP_ID or current["current_release_id"] != expected_release:
        raise ValueError("Unexpected app or active release")
    snapshot = next(r["config_snapshot"] for r in current["releases"] if r["release_id"] == expected_release)
    baseline = {**REFS, "asset_refs": [*REFS["asset_refs"], {"asset_id": INBOUND}],
                "service_refs": [{"service_id": SERVICE, "version": "v1.2"}]}
    if snapshot["capability_refs"] != baseline:
        raise ValueError("Current release does not match the established inbound and replenishment scope")
    config = deepcopy(snapshot)
    config["capability_refs"]["asset_refs"].extend({"asset_id": a} for a in ASSETS)
    if current["draft"] not in (snapshot, config):
        raise ValueError("Unrelated draft edits; refusing replacement")
    if not apply:
        return {"applied": False, "asset_ids": ASSETS}
    grants = []
    committed = False
    try:
        for asset in ASSETS:
            grants.append(ensure_grant(fg, ASSET_READ(asset)))
        saved = fg.call("PUT", APP_PATH, BUILDER, {"expected_draft_revision": current["draft_revision"], **config})
        revision = saved["draft_revision"]
        token = ensure_grant(fg, TEMP_PUBLISHER)
        try:
            result = fg.call("POST", APP_PATH + "/release-checks", USER, {"expected_draft_revision": revision})
            if result["status"] != "PASS" or result.get("draft_revision") != revision:
                raise ValueError("Release check failed; no rollout")
            result = fg.call("POST", APP_PATH + "/releases", USER, {
                "check_id": result["check_id"], "expected_draft_revision": revision,
                "expected_current_release_id": expected_release, "release_note": "Approved local supplier and commitment history facts",
            })
            committed = True
            if result["config_snapshot"] != config:
                raise ValueError("Unexpected published snapshot")
        finally:
            if fg.call("DELETE", f"/governance/grants/{token}", ADMIN).get("success") is not True:
                raise RuntimeError("Temporary publication grant must be removed")
            require_user_not_manager(fg)
    finally:
        if not committed and grants:
            actual = fg.call("GET", APP_PATH, BUILDER)
            if actual["current_release_id"] == expected_release:
                for grant in grants:
                    if fg.call("DELETE", f"/governance/grants/{grant}", ADMIN).get("success") is not True:
                        raise RuntimeError("Unpublished asset grant must be removed")
    exact_grants(fg, extra=tuple(map(ASSET_READ, (INBOUND, *ASSETS))))
    return {"applied": True, "asset_ids": ASSETS, "release_id": result["release_id"]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expected-release", required=True)
    cli.add_argument("--apply", action="store_true")
    args = cli.parse_args()
    print(json.dumps(publish(FG(), args.expected_release, args.apply)))
