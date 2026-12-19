#!/usr/bin/env python3
"""Prepare and publish the exact tenant-42 loopback Cognara pilot via F/G."""

import argparse
import ipaddress
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


API = "/api/v1/cognitive"
NAME = "cognara-cross-business-local"
DESCRIPTION = "本地跨场景试点：仅使用已验证且明确授权的能力。"
ORDER = "7877fb757aed4d6dadbe9abf149e5329"
GRAPH = "f5406c9bee6d430992be8ec0c8c88972"
SERVICE = {"service_id": "replenishment-gap", "version": "v1.1"}
FEATURES = ("context", "relational", "graph", "service")
EMPTY_REFS = {"asset_refs": [], "service_refs": [], "tool_names": []}


class RefuseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class FG:
    def __init__(self, base):
        parsed = urlsplit(base)
        if (parsed.scheme != "http" or not parsed.port or parsed.username or parsed.password
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment
                or not ipaddress.ip_address(parsed.hostname or "").is_loopback):
            raise ValueError("F/G URL must be an HTTP loopback IP literal and explicit port")
        self.base = base.rstrip("/") + API
        self.opener = build_opener(ProxyHandler({}), RefuseRedirect())

    def call(self, method, path, actor, body=None):
        request = Request(self.base + path, method=method,
                          headers={"Authorization": "Bearer " + actor,
                                   "Content-Type": "application/json"},
                          data=None if body is None else json.dumps(body).encode())
        try:
            with self.opener.open(request, timeout=45) as response:
                return json.load(response)
        except HTTPError as error:
            raise RuntimeError(f"{method} {path} returned HTTP {error.code}") from error
        except URLError as error:
            raise RuntimeError(f"{method} {path} failed: {error.reason}") from error

    def verify_local_identities(self, *actors):
        for actor in actors:
            me = self.call("GET", "/me", actor)
            if (me.get("actor_user_id"), me.get("tenant_id"), me.get("scope")) != (actor, "42", "east"):
                raise ValueError("Expected the tenant-42/east demo identity on the loopback F/G host")


def app_path(app_id):
    if not isinstance(app_id, str) or re.fullmatch(r"app_[0-9a-f]{24}", app_id) is None:
        raise ValueError("Expected a generated app ID")
    return "/apps/" + app_id


def require_pilot(app, app_id):
    if (app.get("app_id"), app.get("tenant_id"), app.get("owner_id"),
            app.get("draft", {}).get("basic", {}).get("name")) != (app_id, "42", "demo-engineer", NAME):
        raise ValueError("App is not the prepared pilot; refusing to change it")


def prepare(fg):
    fg.verify_local_identities("demo-engineer", "demo-admin")
    cursor = None
    matches = []
    while True:
        query = {"purpose": "MANAGE", "query": NAME, "limit": 50}
        if cursor:
            query["cursor"] = cursor
        page = fg.call("GET", "/apps?" + urlencode(query), "demo-admin")
        matches.extend(app for app in page["items"] if app["draft"]["basic"]["name"] == NAME)
        cursor = page.get("next_cursor")
        if not cursor:
            break
    if len(matches) > 1:
        raise ValueError("Multiple pilot apps exist; resolve duplicates before proceeding")
    app = matches[0] if matches else fg.call("POST", "/apps", "demo-engineer", {
        "creation_mode": "BLANK", "name": NAME, "description": DESCRIPTION,
    })
    app_id = app["app_id"]
    app_path(app_id)
    require_pilot(app, app_id)
    return {"app_id": app_id, "reused": bool(matches)}


def load_validation(path, app_id):
    """Require qualified probes from the same local app/user; records are operator-reviewed."""
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    if (doc.get("app_id"), doc.get("tenant_id"), doc.get("user_id"), doc.get("scope")) != (
            app_id, "42", "demo-user", "east"):
        raise ValueError("Validation record belongs to a different app, tenant, user or scope")
    checks = doc.get("checks")
    if not isinstance(checks, dict) or not checks or set(checks) - set(FEATURES):
        raise ValueError("Select one or more supported validation checks")
    if "relational" in checks and "context" not in checks:
        raise ValueError("Order relational execution requires qualified discovery and context")
    for feature, probe in checks.items():
        target = {"context": ORDER, "relational": ORDER, "graph": GRAPH,
                  "service": "replenishment-gap@v1.1"}[feature]
        if (not isinstance(probe, dict) or probe.get("target") != target or probe.get("status") != "PASS"
                or not isinstance(probe.get("evidence_ref"), str) or not probe["evidence_ref"].strip()):
            raise ValueError(f"Missing exact passing probe evidence for {feature}")
    return frozenset(checks)


def config(features, model):
    tools, assets, services = [], [], []
    prompt = ["只用本应用明确授权的工具和资源。结论必须来自工具证据；工具拒绝、空结果或未验证时说明限制。"
              "不得猜测业务事实或提交 SQL、SPARQL、URL、身份、版本绑定、ConfigRef 或 Mapping。"]
    if "context" in features:
        assets.append({"asset_id": ORDER})
        tools.extend(["cognitive_discover_assets", "cognitive_get_asset_context"])
        prompt.append(f"业务对象和字段先从目录和上下文确认。受控业务资产 ID：{ORDER}。")
    if "relational" in features:
        tools.append("cognitive_execute_relational")
        prompt.append("订单、产品、库存或 BOM 记录仅通过受控关系查询读取。SO1002 使用 "
                      "operation=LIST、object_item=customer-order、subject=urn:abc-val:customer-order/SO1002；"
                      "field_item 每次选一个：customer-order.order_id、customer-order.status、"
                      "customer-order.quantity、customer-order.requested_date、customer-order.committed_date、"
                      "customer-order.created_at；客户关联的精确 field_item 是 customer_ref（不带 customer-order. 前缀），对返回的客户 subject 以 "
                      "object_item=customer 查询 customer.customer_name；"
                      "关联产品使用 field_item=orders。对返回的产品 subject 使用 object_item=finished-item，"
                      "查询 finished-item.item_id 或 finished-item.item_description。一个问题需要多个字段时可发起多个查询。"
                      "明确只问客户、下单时间或商品时，不查未问的状态和交期。客户关联和下单时间可在同一轮工具调用中请求。"
                      "BOM 不是销售订单行，不得虚构订单行号。其余对象只用已公布字段。"
                      "这些是固定的本地演示记录，不能描述为全量业务数据。")
    if "graph" in features:
        assets.append({"asset_id": GRAPH})
        tools.append("cognitive_execute_task")
        prompt.append(f"BL-02 替代线问题使用 GRAPH_QUERY，资产 ID {GRAPH}。"
                      "payload 只接受 start、predicate、direction、depth。depth=1；predicate 固定为 "
                      "urn:enterprise-cognitive-platform:supply-chain#has_line_alternative。"
                      "正向 OUT 的 start 是 https://example.invalid/t04/supply-chain/BOMLevel/BL-02；"
                      "反向 IN 的 start 是 https://example.invalid/t04/supply-chain/AlternativeItem/ALT-01 "
                      "或 https://example.invalid/t04/supply-chain/AlternativeItem/ALT-02。")
    if "service" in features:
        services.append(SERVICE)
        tools.append("cognitive_call_service")
        prompt.append("渠道补货缺口走已发布的 replenishment-gap v1.1 服务；缺少必要输入时先询问。")
    return {"basic": {"name": NAME, "description": DESCRIPTION},
            "model_prompt": {"model_id": model, "prompt": "\n".join(prompt)},
            "capability_refs": {"asset_refs": assets, "service_refs": services, "tool_names": tools},
            "conversation_defaults": {"welcome": "请说明要核实的业务问题。", "suggested_questions": []}}


def grant(fg, subject_type, subject_id, resource_type, resource_id, action):
    expected = dict(subject_type=subject_type, subject_id=subject_id, resource_type=resource_type,
                    resource_id=resource_id, action=action, scope="east")
    row = fg.call("POST", "/governance/grants", "demo-admin", expected)
    grant_id = row.get("grant_id")
    if not grant_id or any(row.get(key) != value for key, value in expected.items()):
        raise ValueError("Grant response did not match the exact requested scope")
    print(f"Grant {grant_id}: {subject_id} {action} {resource_id}", file=sys.stderr)
    return grant_id


def publish(fg, app_id, features, model, expected_release=None):
    fg.verify_local_identities("demo-admin", "demo-user")
    path = app_path(app_id)
    # Before the management grants exist, the demo builder can read the draft.
    # Afterwards only the explicitly authorized demo user can manage it.
    try:
        current = fg.call("GET", path, "demo-user")
    except RuntimeError as error:
        if not str(error).endswith(("HTTP 403", "HTTP 404")):
            raise
        current = fg.call("GET", path, "demo-engineer")
    require_pilot(current, app_id)
    cfg = config(features, model)
    prior = current.get("current_release_id")
    if expected_release is not None and prior != expected_release:
        raise ValueError("Active release differs from the reviewed migration base")
    reuse = False
    if prior:
        matching = [rel for rel in current.get("releases", []) if rel.get("release_id") == prior]
        if len(matching) != 1:
            raise ValueError("Could not resolve the active pilot release uniquely")
        active = matching[0]["config_snapshot"]
        reuse = active == cfg
        if not reuse and expected_release is None:
            raise ValueError("Existing pilot release differs; use a reviewed migration, not an overwrite")
        if not reuse and current["draft"] not in (active, cfg):
            raise ValueError("Pilot draft has independent edits; refusing to overwrite it")
    elif current["draft"] != cfg and current["draft"]["capability_refs"] != EMPTY_REFS:
        raise ValueError("Prepared draft already has different capabilities; refusing to overwrite it")

    grants = [grant(fg, "USER", "demo-user", "APPLICATION", app_id, action)
              for action in ("application.edit", "application.publish")]
    if not reuse:
        revision = current["draft_revision"]
        if current["draft"] != cfg:
            saved = fg.call("PUT", path, "demo-user", {"expected_draft_revision": revision, **cfg})
            revision = saved["draft_revision"]
        check = fg.call("POST", path + "/release-checks", "demo-user", {"expected_draft_revision": revision})
        if check.get("status") != "PASS" or check.get("draft_revision") != revision:
            raise ValueError("F/G release check failed; no release or runtime grants were created")

    for asset in cfg["capability_refs"]["asset_refs"]:
        asset_id = asset["asset_id"]
        actions = ["asset.context.read"]
        if asset_id == GRAPH or "relational" in features:
            actions.append("execution.invoke")
        grants.extend(grant(fg, "APPLICATION", app_id, "ASSET", asset_id, action) for action in actions)
    if "service" in features:
        grants.append(grant(fg, "APPLICATION", app_id, "SERVICE", SERVICE["service_id"], "service.invoke"))
    release_id = prior
    if not reuse:
        release = fg.call("POST", path + "/releases", "demo-user", {
            "check_id": check["check_id"], "expected_draft_revision": revision,
            "expected_current_release_id": prior, "release_note": "Validated local cross-business pilot",
        })
        release_id = release["release_id"]
    grants.append(grant(fg, "USER", "demo-user", "APPLICATION", app_id, "application.use"))
    return {"app_id": app_id, "release_id": release_id, "features": sorted(features), "grant_ids": grants}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fg-url", required=True, help="HTTP loopback IP and port of the local demo F/G")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", help="Find or create the uniquely named blank pilot app")
    run = commands.add_parser("publish", help="Publish the capabilities qualified for that generated app")
    run.add_argument("--app-id", required=True)
    run.add_argument("--model-id", required=True)
    run.add_argument("--validation", type=Path, required=True)
    run.add_argument("--expected-current-release", help="Explicit base release for a reviewed migration")
    args = parser.parse_args()
    try:
        fg = FG(args.fg_url)
        if args.command == "prepare":
            result = prepare(fg)
        else:
            app_path(args.app_id)
            if not args.model_id.strip() or args.model_id == "validation-only":
                raise ValueError("Use a real configured model, not validation-only")
            result = publish(fg, args.app_id, load_validation(args.validation, args.app_id), args.model_id,
                             args.expected_current_release)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Pilot publication stopped: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
