#!/usr/bin/env python3
"""Create or reuse the exact blank F/G application on the loopback demo host."""

import argparse
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


API = "http://127.0.0.1:8080/api/v1/cognitive"
NAME = "企业业务 MCP 共享试用"
DESCRIPTION = "本地企业业务 MCP 共享试用；仅使用经授权并验证的能力。"
PILOT_APP_ID = "app_58321ea49e04ecc0129902e3"
TENANT = "42"
SCOPE = "east"
BUILDER = "demo-engineer"
ADMIN = "demo-admin"
USER = "demo-user"


class RefuseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class FGStatusError(ValueError):
    def __init__(self, method, path, status):
        self.status = status
        super().__init__(f"F/G {method} {path.split('?')[0]} failed with HTTP {status}")


class FG:
    def __init__(self):
        self.opener = build_opener(ProxyHandler({}), RefuseRedirect())

    def call(self, method, path, actor, data=None):
        # The isolated demo host uses the actor ID as its demo bearer value.
        request = Request(
            API + path,
            method=method,
            headers={"Authorization": f"Bearer {actor}", "Content-Type": "application/json"},
            data=None if data is None else json.dumps(data).encode("utf-8"),
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                return json.load(response)
        except HTTPError as error:
            raise FGStatusError(method, path, error.code) from error
        except URLError as error:
            raise ValueError(f"F/G {method} did not reach the local API") from error


def find_matches(fg, actor, purpose):
    cursor = None
    seen_cursors = set()
    matches = []
    while True:
        query = {"purpose": purpose, "query": NAME, "limit": 50}
        if cursor:
            query["cursor"] = cursor
        page = fg.call("GET", "/apps?" + urlencode(query), actor)
        matches.extend(
            app for app in page["items"] if app["draft"]["basic"]["name"] == NAME
        )
        cursor = page.get("next_cursor")
        if not cursor:
            return matches
        if cursor in seen_cursors:
            raise ValueError("F/G returned a repeated app-list cursor")
        seen_cursors.add(cursor)


def require_blank(app, app_id):
    draft = app["draft"]
    refs = draft["capability_refs"]
    if (
        app["app_id"] != app_id
        or app["tenant_id"] != TENANT
        or app["owner_id"] != BUILDER
        or not app["draft_revision"]
        or app["current_release_id"] is not None
        or app["releases"] != []
        or draft["basic"]["name"] != NAME
        or draft["model_prompt"] != {
            "model_id": "validation-only", "prompt": "仅使用已授权能力，明确来源与限制。"
        }
        or draft["conversation_defaults"] != {"welcome": "", "suggested_questions": []}
        or refs.get("mcp_tools", []) != []
        or any(refs[field] != [] for field in ("asset_refs", "service_refs", "tool_names"))
    ):
        raise ValueError("The exact-name application is not an untouched blank demo draft")


def verify_identities(fg):
    for actor, role in ((ADMIN, "admin"), (BUILDER, "engineer"), (USER, "user")):
        me = fg.call("GET", "/me", actor)
        if (me["actor_user_id"], me["tenant_id"], me["scope"], me["role"]) != (
            actor, TENANT, SCOPE, role
        ):
            raise ValueError("Expected the predefined identities of the loopback demo host")


def prepare(fg):
    """Find or create one blank app; serialize this operation on the demo host."""
    verify_identities(fg)
    matches = find_matches(fg, ADMIN, "MANAGE")
    if len(matches) > 1:
        raise ValueError("Multiple exact-name applications exist; resolve them before proceeding")
    if find_matches(fg, USER, "USE"):
        raise ValueError("The demo user already sees an exact-name published application")
    app = matches[0] if matches else fg.call("POST", "/apps", BUILDER, {
        "creation_mode": "BLANK", "name": NAME, "description": DESCRIPTION,
    })
    app_id = app["app_id"]
    if app_id == PILOT_APP_ID or re.fullmatch(r"app_[0-9a-f]{24}", app_id) is None:
        raise ValueError("Expected a generated ID distinct from the cross-business pilot")
    draft = fg.call("GET", f"/apps/{app_id}", BUILDER)
    require_blank(draft, app_id)
    if [row["app_id"] for row in find_matches(fg, ADMIN, "MANAGE")] != [app_id]:
        raise ValueError("The shared demo application could not be verified as unique")
    return {
        "app_id": app_id,
        "draft_revision": draft["draft_revision"],
        "current_release_id": None,
        "reused": bool(matches),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        result = prepare(FG())
    except (KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Preparation stopped: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
