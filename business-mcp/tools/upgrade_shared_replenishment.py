#!/usr/bin/env python3
"""Change only the reviewed shared application's replenishment release reference."""

import argparse
import copy
import json

from publish_shared_demo_app import (
    ADMIN, APP_ID, APP_PATH, BUILDER, FG, ORDER, REFS, SERVICE, TEMP_PUBLISHER,
    USER, ensure_grant, exact_grants, require_user_not_manager, verify_identities,
)


def upgrade(fg, expected_release, *, apply=False):
    verify_identities(fg)
    require_user_not_manager(fg)
    exact_grants(fg)
    current = fg.call("GET", APP_PATH, BUILDER)
    if current["app_id"] != APP_ID or current["current_release_id"] != expected_release:
        raise ValueError("Unexpected shared application or active release")
    active = next(r for r in current["releases"] if r["release_id"] == expected_release)["config_snapshot"]
    if active["capability_refs"] != REFS:
        raise ValueError("Active capabilities differ from the reviewed version")
    cfg = copy.deepcopy(active)
    cfg["capability_refs"]["service_refs"] = [{"service_id": SERVICE, "version": "v1.2"}]
    cfg["model_prompt"]["prompt"] = cfg["model_prompt"]["prompt"].replace(
        "replenishment-gap v1.1", "replenishment-gap v1.2"
    )
    if current["draft"] not in (active, cfg):
        raise ValueError("Unrelated draft edits; refusing to overwrite")
    if not apply:
        return {"app_id": APP_ID, "asset_id": ORDER, "base": expected_release, "version": "v1.2", "applied": False}
    saved = fg.call("PUT", APP_PATH, BUILDER, {"expected_draft_revision": current["draft_revision"], **cfg})
    revision = saved["draft_revision"]
    temporary = ensure_grant(fg, TEMP_PUBLISHER)
    try:
        checked = fg.call("POST", APP_PATH + "/release-checks", USER, {"expected_draft_revision": revision})
        if checked["status"] != "PASS" or checked.get("draft_revision") != revision:
            raise ValueError("Release verification failed")
        result = fg.call("POST", APP_PATH + "/releases", USER, {
            "check_id": checked["check_id"], "expected_draft_revision": revision,
            "expected_current_release_id": expected_release, "release_note": "Verified multi-order replenishment",
        })
        if result["config_snapshot"] != cfg:
            raise ValueError("Unexpected published snapshot")
    finally:
        revoked = fg.call("DELETE", f"/governance/grants/{temporary}", ADMIN)
        if revoked.get("success") is not True:
            raise ValueError("Temporary publication authorization requires revocation: " + temporary)
        require_user_not_manager(fg)
    return {"app_id": APP_ID, "release_id": result["release_id"], "version": "v1.2", "applied": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-release", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print(json.dumps(upgrade(FG(), args.expected_release, apply=args.apply), ensure_ascii=False))
