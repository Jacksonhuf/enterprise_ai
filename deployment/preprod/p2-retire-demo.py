"""One-time narrowly scoped JSON state migration. Never edit live state directly."""
import argparse
import copy
import datetime
import json
import pathlib
import re
import uuid

APP = "channel-replenishment"
TENANT = "42"
RELEASE = "release-seed-1"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def migrate(state, run):
    require(isinstance(state, dict), "Unexpected state root")
    apps = state.get("apps")
    require(isinstance(apps, dict) and APP in apps, "Seed identity absent")
    old = apps[APP]
    require(isinstance(old, dict) and old.get("app_id") == APP and
            old.get("tenant_id") == TENANT and old.get("agent_id") == "agent-validation" and
            old.get("owner_id") == "demo-engineer" and
            old.get("draft", {}).get("basic", {}).get("name") == "渠道补货助手",
            "Seed identity differs; stop")
    release = old.get("current_release_id")
    require("current_release_id" in old and release in (RELEASE, None),
            "Seed has a different publication; stop")
    require(isinstance(old.get("releases"), list) and
            any(isinstance(r, dict) and r.get("release_id") == RELEASE and r.get("app_id") == APP
                for r in old["releases"]), "Original release absent; stop")
    grants = state.get("grants")
    audit = state.get("audit")
    require(isinstance(grants, list) and all(isinstance(g, dict) for g in grants),
            "Unexpected grant schema")
    require(audit is None or isinstance(audit, list), "Unexpected audit schema")
    require("audit" in state, "Audit missing")
    target = []
    for i, g in enumerate(grants):
        if g.get("tenant_id") == TENANT and (
                (g.get("resource_type") == "APPLICATION" and g.get("resource_id") == APP) or
                (g.get("subject_type") == "APPLICATION" and g.get("subject_id") == APP)):
            require(type(g.get("active")) is bool and isinstance(g.get("grant_id"), str),
                    "Unexpected target grant schema")
            if g["active"]:
                target.append(i)
    if release is None and not target:
        return state, False, 0
    new = copy.deepcopy(state)
    new["apps"][APP]["current_release_id"] = None
    if new["audit"] is None:
        new["audit"] = []
    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    def event(action, resource):
        new["audit"].append(dict(tenant_id=TENANT, event_id=str(uuid.uuid4()), occurred_at=now,
            actor_user_id="system-maintenance", client_id="github-actions",
            action=action, resource_id=resource, outcome="success", request_id="p2-479-" + run))
    if release is not None:
        event("maintenance.application.retire", APP)
    for i in target:
        new["grants"][i]["active"] = False
        event("maintenance.grant.revoke", new["grants"][i]["grant_id"])
    # Independently reverse the allowed changes, require everything else unchanged.
    restored = copy.deepcopy(new)
    restored["apps"][APP]["current_release_id"] = release
    for i in target:
        restored["grants"][i]["active"] = True
    restored["audit"] = audit
    require(restored == state, "Unexpected state mutation")
    return new, True, len(target)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("state", type=pathlib.Path)
    p.add_argument("--run", required=True)
    p.add_argument("--output", type=pathlib.Path)
    args = p.parse_args()
    require(re.fullmatch(r"[0-9]+", args.run), "Invalid run ID")
    require(args.state.is_file() and not args.state.is_symlink() and
            args.state.stat().st_size < 50_000_000, "State path unsafe")
    def pairs(items):
        d = {}
        for k,v in items:
            require(k not in d, "Duplicate JSON field")
            d[k]=v
        return d
    state = json.loads(args.state.read_text(encoding="utf-8"), object_pairs_hook=pairs)
    new, changed, count = migrate(state, args.run)
    if args.output:
        require(args.output != args.state and not args.output.exists(), "Output already exists")
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            f.write("\n")
        require(json.loads(args.output.read_text(encoding="utf-8")) == new, "Candidate verification failed")
    print("DEMO_PLAN=" + ("retire" if changed else "already_retired"))
    print("ACTIVE_DEMO_GRANTS_TO_REVOKE=" + str(count))
    print("OTHER_STATE_PRESERVED")


if __name__ == "__main__":
    main()
