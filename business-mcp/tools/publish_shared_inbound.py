"""Add only the reviewed read-only inbound asset to the existing demo release."""

import argparse
from copy import deepcopy
import json

from publish_shared_demo_app import (
    ADMIN, APP_ID, APP_PATH, BUILDER, FG, REFS, SERVICE, TEMP_PUBLISHER, USER,
    ensure_grant, exact_grants, grant_payload, require_user_not_manager, verify_identities,
)

ASSET = "c9f09c8bd98341afbc1502a12a07d480"


def publish(fg, expected_release, apply=False):
    verify_identities(fg)
    require_user_not_manager(fg)
    exact_grants(fg)
    current = fg.call("GET", APP_PATH, BUILDER)
    if current["app_id"] != APP_ID or current["current_release_id"] != expected_release:
        raise ValueError("Unexpected app or release")
    snapshot = next(r["config_snapshot"] for r in current["releases"] if r["release_id"] == expected_release)
    baseline = {**REFS, "service_refs": [{"service_id": SERVICE, "version": "v1.2"}]}
    if snapshot["capability_refs"] != baseline:
        raise ValueError("Expected the unchanged shared replenishment release")
    config = deepcopy(snapshot)
    config["capability_refs"]["asset_refs"].append({"asset_id": ASSET})
    if current["draft"] not in (snapshot, config):
        raise ValueError("Unrelated draft edits; refusing to overwrite")
    if not apply:
        return {"app_id": APP_ID, "asset_id": ASSET, "base_release": expected_release, "applied": False}
    # The candidate host must already return this asset; F/G release-checks
    # are the final trusted gate. Do not grant a raw execution capability.
    scoped = grant_payload("APPLICATION", APP_ID, "ASSET", ASSET, "asset.context.read")
    asset_grant = ensure_grant(fg, scoped)
    committed = False
    try:
        saved = fg.call("PUT", APP_PATH, BUILDER, {"expected_draft_revision": current["draft_revision"], **config})
        revision = saved["draft_revision"]
        temporary = ensure_grant(fg, TEMP_PUBLISHER)
        try:
            check = fg.call("POST", APP_PATH + "/release-checks", USER, {"expected_draft_revision": revision})
            if check["status"] != "PASS" or check.get("draft_revision") != revision:
                raise ValueError("F/G inbound release checks failed")
            published = fg.call("POST", APP_PATH + "/releases", USER, {
                "check_id": check["check_id"], "expected_draft_revision": revision,
                "expected_current_release_id": expected_release, "release_note": "Local approved read-only inbound facts",
            })
            committed = True
            if published["config_snapshot"] != config:
                raise ValueError("Unexpected published snapshot")
        finally:
            if fg.call("DELETE", f"/governance/grants/{temporary}", ADMIN).get("success") is not True:
                raise RuntimeError("Revoke temporary publication grant before using the app")
            require_user_not_manager(fg)
    finally:
        if not committed:
            # A lost reply can still mean publication happened. Revoke only
            # when the old release is verified to remain the active release.
            verified = fg.call("GET", APP_PATH, BUILDER)
            if verified["current_release_id"] == expected_release:
                if fg.call("DELETE", f"/governance/grants/{asset_grant}", ADMIN).get("success") is not True:
                    raise RuntimeError("Revoke the unpublished asset grant manually")
    return {"app_id": APP_ID, "asset_id": ASSET, "release_id": published["release_id"], "applied": True}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expected-release", required=True)
    cli.add_argument("--apply", action="store_true")
    args = cli.parse_args()
    print(json.dumps(publish(FG(), args.expected_release, args.apply)))
