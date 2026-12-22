#!/usr/bin/env python3
"""Plan or apply the checked first release of the local shared MCP demo app."""

import argparse
import json
import re
import sys
from urllib.parse import urlencode

from prepare_shared_demo_app import (
    ADMIN,
    BUILDER,
    DESCRIPTION,
    FG,
    FGStatusError,
    NAME,
    PILOT_APP_ID,
    SCOPE,
    TENANT,
    USER,
    find_matches,
    require_blank,
    verify_identities,
)


APP_ID = "app_9fdb954ba1f799914d0ec004"
APP_PATH = f"/apps/{APP_ID}"
PILOT_RELEASE = "release_b6a10b2ffc85cb5b38cd2e3d"
MODEL = "local-agent-449"
ORDER = "7877fb757aed4d6dadbe9abf149e5329"
GRAPH = "f5406c9bee6d430992be8ec0c8c88972"
SERVICE = "replenishment-gap"
REFS = {
    "asset_refs": [{"asset_id": ORDER}, {"asset_id": GRAPH}],
    "service_refs": [{"service_id": SERVICE, "version": "v1.1"}],
    "tool_names": [
        "cognitive_discover_assets",
        "cognitive_get_asset_context",
        "cognitive_execute_relational",
        "cognitive_execute_task",
        "cognitive_call_service",
    ],
}


def grant_payload(subject_type, subject_id, resource_type, resource_id, action):
    return dict(subject_type=subject_type, subject_id=subject_id, resource_type=resource_type,
                resource_id=resource_id, action=action, scope=SCOPE)


RUNTIME_GRANTS = [
    grant_payload("APPLICATION", APP_ID, "ASSET", asset, action)
    for asset in (ORDER, GRAPH)
    for action in ("asset.context.read", "execution.invoke")
] + [grant_payload("APPLICATION", APP_ID, "SERVICE", SERVICE, "service.invoke")]
USER_GRANT = grant_payload("USER", USER, "APPLICATION", APP_ID, "application.use")
READER_GRANT = grant_payload("USER", BUILDER, "APPLICATION", APP_ID, "application.edit")
TEMP_PUBLISHER = grant_payload("USER", USER, "APPLICATION", APP_ID, "application.publish")


def matches(row, expected):
    return row["tenant_id"] == TENANT and row["active"] is True and all(
        row.get(key) == value for key, value in expected.items()
    )


def exact_grants(fg, *, extra=()):
    query = {"query": APP_ID, "status": "ACTIVE", "limit": 100}
    result = fg.call("GET", "/governance/grants?" + urlencode(query), ADMIN)
    if result["next_cursor"] is not None:
        raise ValueError("Too many grants reference the shared application; review them manually")
    rows = [row for row in result["items"]
            if APP_ID in (row["subject_id"], row["resource_id"])]
    expected = [*RUNTIME_GRANTS, USER_GRANT, READER_GRANT, *extra]
    for row in rows:
        if not any(matches(row, grant) for grant in expected):
            raise ValueError("An unexpected active grant references the shared application")
    for grant in expected:
        if sum(matches(row, grant) for row in rows) > 1:
            raise ValueError("Duplicate active grants reference the shared application")
    return rows


def validate_snapshot(app, release_id, expected):
    active = [r for r in app["releases"] if r["release_id"] == release_id]
    if len(active) != 1 or any(active[0]["config_snapshot"][k] != v for k, v in expected.items()):
        raise ValueError("Active release does not match the reviewed configuration")
    return active[0]["config_snapshot"]


def require_user_not_manager(fg):
    try:
        fg.call("GET", APP_PATH, USER)
    except FGStatusError as error:
        if error.status == 403:
            return
        raise
    raise ValueError("The business user must not have application management permissions")


def plan(fg):
    verify_identities(fg)
    if [row["app_id"] for row in find_matches(fg, ADMIN, "MANAGE")] != [APP_ID]:
        raise ValueError("Could not identify the exact shared application uniquely")
    current = fg.call("GET", APP_PATH, BUILDER)
    if (current["app_id"], current["owner_id"], current["tenant_id"]) != (APP_ID, BUILDER, TENANT):
        raise ValueError("Shared application identity does not match")
    require_user_not_manager(fg)
    rows = exact_grants(fg)
    pilot = fg.call("GET", f"/apps/{PILOT_APP_ID}", USER)
    if (pilot["app_id"], pilot["tenant_id"], pilot["current_release_id"]) != (
        PILOT_APP_ID, TENANT, PILOT_RELEASE
    ):
        raise ValueError("The reviewed pilot release is no longer active; review source drift")
    source = validate_snapshot(pilot, PILOT_RELEASE, {"capability_refs": REFS})
    if source["model_prompt"]["model_id"] != MODEL:
        raise ValueError("The reviewed model does not match the pilot release")
    models = fg.call("GET", "/models", BUILDER)["items"]
    if not any(row["id"] == MODEL for row in models):
        raise ValueError("The reviewed model is not available to the builder")
    cfg = {
        "basic": {"name": NAME, "description": DESCRIPTION},
        "model_prompt": source["model_prompt"],
        "capability_refs": REFS,
        "conversation_defaults": source["conversation_defaults"],
    }
    prior = current["current_release_id"]
    if prior is None:
        if current["releases"] or any(matches(row, USER_GRANT) for row in rows):
            raise ValueError("Unpublished app unexpectedly has historical releases or user access")
        if current["draft"] != cfg:
            require_blank(current, APP_ID)
    else:
        validate_snapshot(current, prior, cfg)
        if current["draft"] != cfg:
            raise ValueError("The published app has independent draft edits; refusing to overwrite")
    return current, cfg


def ensure_grant(fg, expected):
    row = fg.call("POST", "/governance/grants", ADMIN, expected)
    if not matches(row, expected) or not re.fullmatch(r"grant_[0-9a-f]{24}", row["grant_id"]):
        raise ValueError("F/G did not confirm the exact requested grant")
    return row["grant_id"]


def publish_checked(fg, actor, cfg, revision):
    check = fg.call("POST", APP_PATH + "/release-checks", actor,
                    {"expected_draft_revision": revision})
    if check["status"] != "PASS" or check.get("draft_revision") != revision:
        raise ValueError("F/G release check did not pass for the current draft revision")
    for grant in RUNTIME_GRANTS:
        ensure_grant(fg, grant)
    released = fg.call("POST", APP_PATH + "/releases", actor, {
        "check_id": check["check_id"],
        "expected_draft_revision": revision,
        "expected_current_release_id": None,
        "release_note": "Reviewed local business MCP shared demo",
    })
    if (released["app_id"] != APP_ID or released["config_snapshot"] != cfg
            or released["published_by"] != actor):
        raise ValueError("F/G did not return the exact publication")
    return released["release_id"]


def apply(fg, current, cfg, temporary_publisher=False):
    release_id = current["current_release_id"]
    revision = current["draft_revision"]
    temporary_id = None
    if release_id is None:
        if current["draft"] != cfg:
            saved = fg.call("PUT", APP_PATH, BUILDER, {"expected_draft_revision": revision, **cfg})
            if saved["app_id"] != APP_ID or saved["draft"] != cfg:
                raise ValueError("F/G did not save the expected draft")
            revision = saved["draft_revision"]
        if temporary_publisher:
            # Any management grant disables the demo build-role fallback permanently.
            # Keep the owner's snapshot read via the narrowest available management action.
            ensure_grant(fg, READER_GRANT)
            temporary_id = ensure_grant(fg, TEMP_PUBLISHER)
            print(f"Temporary application.publish grant to revoke: {temporary_id}", file=sys.stderr)
            try:
                release_id = publish_checked(fg, USER, cfg, revision)
            finally:
                revoked = fg.call("DELETE", f"/governance/grants/{temporary_id}", ADMIN)
                if revoked.get("success") is not True:
                    raise ValueError(f"Temporary grant {temporary_id} needs manual revocation")
                require_user_not_manager(fg)
        else:
            release_id = publish_checked(fg, BUILDER, cfg, revision)
    else:
        for grant in RUNTIME_GRANTS:
            ensure_grant(fg, grant)
    active = fg.call("GET", APP_PATH, BUILDER)
    if active["current_release_id"] != release_id:
        raise ValueError("F/G did not confirm the exact active release")
    validate_snapshot(active, release_id, cfg)
    ensure_grant(fg, USER_GRANT)
    listing = find_matches(fg, USER, "USE")
    if [(row["app_id"], row["current_release_id"]) for row in listing] != [(APP_ID, release_id)]:
        raise ValueError("The business user does not see the expected active app")
    require_user_not_manager(fg)
    rows = exact_grants(fg)
    expected_grants = RUNTIME_GRANTS + [USER_GRANT]
    if not all(any(matches(row, grant) for row in rows) for grant in expected_grants):
        raise ValueError("The exact expected grants could not be verified")
    return {"app_id": APP_ID, "release_id": release_id, "draft_revision": revision,
            "revoked_temporary_publish_grant_id": temporary_id,
            "grant_ids": {f'{row["subject_type"]}:{row["resource_id"]}:{row["action"]}': row["grant_id"]
                          for row in rows}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Publish only after the exact upstream bindings were approved and verified")
    parser.add_argument("--temporary-demo-user-publisher", action="store_true",
                        help="Use a temporary exact publish grant for the scoped A4 fixture")
    args = parser.parse_args()
    if args.temporary_demo_user_publisher and not args.apply:
        parser.error("Temporary publisher requires --apply")
    try:
        fg = FG()
        current, cfg = plan(fg)
        result = apply(fg, current, cfg, args.temporary_demo_user_publisher) if args.apply else {
            "mode": "read-only plan", "app_id": APP_ID, "current_release_id": current["current_release_id"],
            "draft_revision": current["draft_revision"], "model_id": MODEL, "capability_refs": REFS,
            "draft_owner_and_snapshot_reader": BUILDER, "runtime_user": USER,
            "runtime_user_application_actions": [USER_GRANT["action"]],
        }
    except (KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Publication stopped: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
