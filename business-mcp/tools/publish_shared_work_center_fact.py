"""Append the synthetic-only work-center day load asset to the shared app."""

import argparse
from copy import deepcopy
import json

from publish_shared_demo_app import (
    ADMIN, APP_ID, APP_PATH, BUILDER, FG, REFS, SERVICE, TEMP_PUBLISHER, USER, ensure_grant,
    exact_grants, grant_payload, matches, require_user_not_manager, verify_identities,
)
from publish_shared_inbound import ASSET as INBOUND
from publish_shared_planning_facts import ASSETS as PLANNING_ASSETS
from publish_shared_qualification_fact import QUALIFICATION


WORK_CENTER = "f0c9bd327aa947ff9634bfc55e1d446b"
ASSET_READ = lambda asset: grant_payload("APPLICATION", APP_ID, "ASSET", asset, "asset.context.read")
EXTRA_GRANTS = tuple(map(ASSET_READ, (INBOUND, *PLANNING_ASSETS, QUALIFICATION)))


def publish(fg, expected_release, apply=False):
    verify_identities(fg)
    require_user_not_manager(fg)
    original = exact_grants(fg, extra=EXTRA_GRANTS)
    for grant in EXTRA_GRANTS:
        if not any(matches(row, grant) for row in original):
            raise ValueError("Current read-only consumer grant is missing")
    current = fg.call("GET", APP_PATH, BUILDER)
    if current["app_id"] != APP_ID or current["current_release_id"] != expected_release:
        raise ValueError("Unexpected app or active release")
    snapshot = next(r["config_snapshot"] for r in current["releases"] if r["release_id"] == expected_release)
    assets = [{"asset_id": a} for a in (INBOUND, *PLANNING_ASSETS, QUALIFICATION)]
    baseline = {**REFS, "asset_refs": [*REFS["asset_refs"], *assets],
                "service_refs": [{"service_id": SERVICE, "version": "v1.3"}]}
    if snapshot["capability_refs"] != baseline:
        raise ValueError("Current release differs from the five read-only assets and v1.3 service")
    config = deepcopy(snapshot)
    config["capability_refs"]["asset_refs"].append({"asset_id": WORK_CENTER})
    if current["draft"] not in (snapshot, config):
        raise ValueError("Unrelated draft edits; refusing replacement")
    if not apply:
        return {"applied": False, "asset_id": WORK_CENTER}
    grant = None
    committed = False
    try:
        grant = ensure_grant(fg, ASSET_READ(WORK_CENTER))
        saved = fg.call("PUT", APP_PATH, BUILDER, {"expected_draft_revision": current["draft_revision"], **config})
        revision = saved["draft_revision"]
        token = ensure_grant(fg, TEMP_PUBLISHER)
        try:
            result = fg.call("POST", APP_PATH + "/release-checks", USER, {"expected_draft_revision": revision})
            if result["status"] != "PASS" or result.get("draft_revision") != revision:
                raise ValueError("Release check failed; no rollout")
            result = fg.call("POST", APP_PATH + "/releases", USER, {
                "check_id": result["check_id"], "expected_draft_revision": revision,
                "expected_current_release_id": expected_release,
                "release_note": "Add synthetic-only work-center day load acceptance asset",
            })
            committed = True
            if result["config_snapshot"] != config:
                raise ValueError("Unexpected published snapshot")
        finally:
            if fg.call("DELETE", f"/governance/grants/{token}", ADMIN).get("success") is not True:
                raise RuntimeError("Temporary publication grant must be removed")
            require_user_not_manager(fg)
    finally:
        if not committed and grant:
            actual = fg.call("GET", APP_PATH, BUILDER)
            if actual["current_release_id"] == expected_release:
                if fg.call("DELETE", f"/governance/grants/{grant}", ADMIN).get("success") is not True:
                    raise RuntimeError("Unpublished asset grant must be removed")
    exact_grants(fg, extra=tuple(map(ASSET_READ, (*(a for a in (INBOUND, *PLANNING_ASSETS, QUALIFICATION)), WORK_CENTER))))
    return {"applied": True, "asset_id": WORK_CENTER, "release_id": result["release_id"]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expected-release", required=True)
    cli.add_argument("--apply", action="store_true")
    args = cli.parse_args()
    print(json.dumps(publish(FG(), args.expected_release, args.apply)))
