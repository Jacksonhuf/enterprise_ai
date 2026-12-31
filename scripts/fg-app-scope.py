#!/usr/bin/env python3
"""Manage which A4 assets an application may read and execute.

Every change goes through the public F/G APIs: explicit asset references in the
draft, per-asset G1 grants, a release check and a new release. Prompt and tools
stay unchanged. Changes are only previewed unless --apply is given.

Credentials come from environment variables and are never printed:
  COGNARA_OPERATOR_TOKEN  application owner (build, edit and publish)
  COGNARA_ADMIN_TOKEN     governance administrator; defaults to the operator
  COGNARA_RUNNER_TOKEN    application user for the `run` command
"""
import argparse
import copy
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TOOLS = ["cognitive_discover_assets", "cognitive_get_asset_context", "cognitive_execute",
         "cognitive_execute_relational", "cognitive_execute_task"]
PROMPT = (
    "你是企业业务分析助手。回答业务问题前，先用发现工具查找相关的指标、规则、术语、知识或业务模型，"
    "再读取其上下文，理解口径、适用范围和所需输入。需要事实、数值或判定时，调用对应的受控执行工具，"
    "只填写上下文声明的输入；缺少必要输入时向用户询问。只依据本轮执行结果陈述业务结论，"
    "分别说明查无数据、无法判定、无权访问、暂不可执行和服务故障，不把它们互相替代。"
    "结果只覆盖部分范围或还有后续页时要明确说明。回答中不出现内部标识、字段名和状态枚举。"
)
READ, EXECUTE = "asset.context.read", "execution.invoke"
PREFIX = "/api/v1/cognitive"


class Failure(Exception):
    def __init__(self, message, status=0, code=""):
        super().__init__(message)
        self.status, self.code = status, code


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


class Client:
    def __init__(self, base, token):
        self.base, self.token = base.rstrip("/"), token
        self.opener = urllib.request.build_opener(NoRedirect)

    def call(self, path, body=None, method=None, timeout=60):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data, method=method, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=timeout) as reply:
                raw = reply.read().decode()
                return json.loads(raw) if "json" in reply.headers.get("Content-Type", "") else raw
        except urllib.error.HTTPError as err:
            try:
                error = json.load(err).get("error", {})
            except (ValueError, AttributeError):
                error = {}
            code = error.get("code", "")
            raise Failure(f"{req.get_method()} {path}: {err.code} {code} {error.get('message', '')}".strip(),
                          err.code, code) from None
        except (urllib.error.URLError, TimeoutError) as err:
            raise Failure(f"{req.get_method()} {path}: {err}") from None

    def api(self, path, body=None, method=None):
        return self.call(PREFIX + path, body, method)

    def pages(self, path, **query):
        query["limit"] = 100
        while True:
            page = self.api(path + "?" + urllib.parse.urlencode(query))
            yield from page.get("items") or []
            if not page.get("next_cursor"):
                return
            query["cursor"] = page["next_cursor"]


def quote(value):
    return urllib.parse.quote(value, safe="")


def asset_id(value):
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        raise argparse.ArgumentTypeError("asset id must be 32 lowercase hex characters")
    return value


def normalized(config):
    """Treat null and empty lists alike when comparing a draft with a release."""
    out = copy.deepcopy(config)
    refs = out["capability_refs"]
    for key in ("asset_refs", "service_refs", "tool_names", "mcp_tools"):
        refs[key] = refs.get(key) or []
    defaults = out["conversation_defaults"]
    defaults["suggested_questions"] = defaults.get("suggested_questions") or []
    return out


def refs_of(config):
    return [ref["asset_id"] for ref in config["capability_refs"].get("asset_refs") or []]


def with_refs(config, ids):
    out = copy.deepcopy(config)
    out["capability_refs"]["asset_refs"] = [{"asset_id": i} for i in ids]
    return out


class Scope:
    def __init__(self, owner, admin, apply, note):
        self.owner, self.admin, self.apply, self.note = owner, admin, apply, note
        self.scope = owner.api("/me").get("scope") or ""

    def describe(self, wanted):
        rows = []
        for asset, actions in wanted.items():
            context = self.owner.api(f"/selectors/assets/{asset}/context?level=EXECUTION_CONTEXT")
            item = (context.get("items") or [{}])[0]
            if item.get("asset_id") != asset or not item.get("resolved_version"):
                raise Failure(f"asset {asset} has no resolved version")
            ready = item.get("execution_readiness", "NOT_READY")
            rows.append({"asset_id": asset, "version": item["resolved_version"],
                         "actions": actions, "execution_readiness": ready})
            if EXECUTE in actions and ready != "READY":
                print(f"warning: {asset} is {ready}; it can be published but will not execute yet", file=sys.stderr)
        return rows

    def grants(self, app):
        return [g for g in self.admin.pages("/governance/grants", status="ACTIVE")
                if g.get("active") and g["subject_type"] == "APPLICATION" and g["subject_id"] == app
                and g["resource_type"] == "ASSET"]

    def grant(self, subject_type, subject, resource_type, resource, action):
        return self.admin.api("/governance/grants", {
            "subject_type": subject_type, "subject_id": subject, "resource_type": resource_type,
            "resource_id": resource, "action": action, "scope": self.scope})["grant_id"]

    def save(self, app, config):
        return self.owner.api(f"/apps/{quote(app['app_id'])}",
                              dict(config, expected_draft_revision=app["draft_revision"]), "PUT")

    def check(self, app):
        check = self.owner.api(f"/apps/{quote(app['app_id'])}/release-checks",
                               {"expected_draft_revision": app["draft_revision"]})
        if check.get("status") != "PASS":
            raise Failure(f"release check blocked: {check.get('issues')}")
        return check["check_id"]

    def publish(self, app, check):
        return self.owner.api(f"/apps/{quote(app['app_id'])}/releases", {
            "check_id": check, "expected_draft_revision": app["draft_revision"],
            "expected_current_release_id": app.get("current_release_id"), "release_note": self.note})["release_id"]

    def load(self, app_id):
        app = self.owner.api(f"/apps/{quote(app_id)}")
        current = next((r for r in app.get("releases") or [] if r["release_id"] == app.get("current_release_id")), None)
        return app, current and current["config_snapshot"]

    def show(self, app_id):
        app, released = self.load(app_id)
        held = {}
        for g in self.grants(app_id):
            held.setdefault(g["resource_id"], []).append(g["action"])
        published = refs_of(released) if released else []
        return {"app_id": app_id, "name": app["draft"]["basic"]["name"], "release_id": app.get("current_release_id"),
                "draft_matches_release": bool(released) and normalized(released) == normalized(app["draft"]),
                "model_id": (released or app["draft"])["model_prompt"]["model_id"],
                "tools": (released or app["draft"])["capability_refs"].get("tool_names") or [],
                "assets": [{"asset_id": i, "actions": sorted(held.get(i, []))} for i in published],
                "granted_outside_release": sorted(set(held) - set(published))}

    def create(self, args, wanted):
        models = {m["id"]: m for m in self.owner.api("/models").get("items") or []}
        model = models.get(args.model)
        if args.model == "validation-only" or not model or not model.get("credential_configured"):
            raise Failure(f"model {args.model} is not a configured model")
        if any(a["draft"]["basic"]["name"] == args.name for a in self.owner.pages("/apps", purpose="MANAGE", query=args.name)):
            raise Failure(f"an application named {args.name} already exists")
        plan = {"create": args.name, "model_id": args.model, "tools": TOOLS, "scope": self.scope,
                "assets": self.describe(wanted), "users": args.user}
        self.grants("")  # Fail before writing when grant administration is unavailable.
        if not self.apply:
            return dict(plan, applied=False)
        app = self.owner.api("/apps", {"creation_mode": "BLANK", "name": args.name, "description": args.description})
        app_id = app["app_id"]
        print(f"created {app_id}", file=sys.stderr)
        try:
            self.owner.api(f"/apps/{quote(app_id)}")
        except Failure as err:
            if err.status != 403:
                raise
            # Hosts with explicit management grants give the creator no implicit rights.
            for action in ("application.edit", "application.publish"):
                self.grant("USER", app["owner_id"], "APPLICATION", app_id, action)
        config = with_refs(app["draft"], list(wanted))
        prompt = Path(args.prompt_file).read_text(encoding="utf-8") if args.prompt_file else PROMPT
        config["model_prompt"] = {"model_id": args.model, "prompt": prompt}
        config["capability_refs"]["tool_names"] = TOOLS
        config["conversation_defaults"]["welcome"] = args.welcome
        app = self.save(app, config)
        check = self.check(app)
        for asset, actions in wanted.items():
            for action in actions:
                self.grant("APPLICATION", app_id, "ASSET", asset, action)
        release = self.publish(app, check)
        for user in args.user:
            self.grant("USER", user, "APPLICATION", app_id, "application.use")
        return dict(plan, applied=True, app_id=app_id, release_id=release)

    def change(self, app_id, wanted, removed):
        app, released = self.load(app_id)
        if not released:
            raise Failure("application has no release")
        before = refs_of(released)
        after = [i for i in before if i not in removed] + [i for i in wanted if i not in before]
        target = with_refs(released, after)
        draft = normalized(app["draft"])
        # A draft equal to the target is left over from an interrupted run of the same change.
        if draft != normalized(released) and draft != normalized(target):
            raise Failure("the draft has unpublished changes; publish or discard them first")
        held = self.grants(app_id)
        revoke = [g for g in held if g["resource_id"] in removed]
        plan = {"app_id": app_id, "base_release_id": app["current_release_id"], "scope": self.scope,
                "add": self.describe(wanted), "remove": sorted(set(removed) & (set(before) | {g["resource_id"] for g in revoke}))}
        if not self.apply:
            return dict(plan, applied=False)
        for g in revoke:
            self.admin.api(f"/governance/grants/{quote(g['grant_id'])}", method="DELETE")
        release = app["current_release_id"]
        if after != before:
            if draft != normalized(target):
                app = self.save(app, target)
            try:
                check = self.check(app)
            except Failure:
                self.save(app, released)
                raise
        for asset, actions in wanted.items():
            for action in actions:
                self.grant("APPLICATION", app_id, "ASSET", asset, action)
        if after != before:
            release = self.publish(app, check)
        return dict(plan, applied=True, release_id=release)


def read_answer(stream):
    answer, done = None, None
    for block in stream.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if fields.get("event") == "answer":
            answer = json.loads(fields["data"])
        elif fields.get("event") == "done":
            done = json.loads(fields["data"]).get("message_id")
    if not answer or answer.get("id") != done:
        raise Failure("answer stream ended without a completed answer")
    return answer


def run_cases(client, app_id, cases):
    """Ask each case in its own session and keep the execution records and evidence."""
    records = []
    for case in cases:
        record = {"id": case["id"], "question": case["question"], "at": datetime.now(timezone.utc).isoformat()}
        records.append(record)
        try:
            session = client.api(f"/apps/{quote(app_id)}/sessions", {"title": str(case["id"])[:80]})["session_id"]
            record["session_id"] = session
            answer = read_answer(client.call(f"/api/v1/agent-chat/{quote(session)}", {"query": case["question"]}, timeout=600))
        except Failure as err:
            record["error"] = {"status": err.status, "code": err.code, "message": str(err)}
            continue
        for key in ("id", "application_release_id", "turn_id", "content", "tool_outcomes", "result"):
            record["message_id" if key == "id" else key] = answer.get(key)
        ids = answer.get("execution_ids") or ([answer["execution_id"]] if answer.get("execution_id") else [])
        record["executions"] = []
        for execution in ids:
            query = urllib.parse.urlencode({"session_id": session, "message_id": answer["id"]})
            try:
                evidence = client.api(f"/evidence/{quote(execution)}?{query}")
                record["executions"].append({"execution_id": execution, "evidence": evidence})
            except Failure as err:
                record["executions"].append({"execution_id": execution, "evidence_error": {"status": err.status, "code": err.code}})
    return records


def client_for(base, *names):
    token = next((os.environ[n] for n in names if os.environ.get(n)), "")
    if not token:
        raise Failure(f"set {names[0]}")
    return Client(base, token)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text, write=False, add=False):
        sub = commands.add_parser(name, help=text)
        if name != "create":
            sub.add_argument("--app", required=True)
        if write:
            sub.add_argument("--apply", action="store_true", help="perform the change")
            sub.add_argument("--note", default=f"fg-app-scope {name}", help="release note")
        if add:
            sub.add_argument("--asset", action="append", default=[], type=asset_id, help="read and execute")
            sub.add_argument("--read-asset", action="append", default=[], type=asset_id, help="read only")
        return sub

    create = command("create", "create and publish an integration application", write=True, add=True)
    create.add_argument("--name", required=True)
    create.add_argument("--model", required=True)
    create.add_argument("--user", action="append", default=[], help="user id granted application.use")
    create.add_argument("--description", default="正式执行链联调应用")
    create.add_argument("--welcome", default="请描述要查询或判断的业务问题。")
    create.add_argument("--prompt-file")
    command("show", "show the published scope and its grants")
    command("add", "add assets to the published scope", write=True, add=True)
    command("remove", "revoke and remove assets", write=True).add_argument(
        "--asset", action="append", required=True, type=asset_id)
    run = command("run", "ask cases and record executions and evidence")
    run.add_argument("--cases", required=True, help='JSON list of {"id", "question"}')
    run.add_argument("--out", required=True, help="new file for the records")
    args = parser.parse_args(argv)

    url = urllib.parse.urlsplit(args.base)
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost", "::1")):
        parser.error("--base must use https unless it is a loopback address")
    try:
        if args.command == "run":
            cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
            if not isinstance(cases, list) or not all(isinstance(c, dict) and c.get("id") and c.get("question") for c in cases):
                raise Failure("cases must be a list of {id, question}")
            runner = client_for(args.base, "COGNARA_RUNNER_TOKEN")
            with open(args.out, "x", encoding="utf-8") as out:
                records = run_cases(runner, args.app, cases)
                json.dump({"app_id": args.app, "records": records}, out, ensure_ascii=False, indent=2)
            failed = sum("error" in r for r in records)
            print(f"{len(records)} cases recorded, {failed} without an answer")
            return 1 if failed else 0
        scope = Scope(client_for(args.base, "COGNARA_OPERATOR_TOKEN"),
                      client_for(args.base, "COGNARA_ADMIN_TOKEN", "COGNARA_OPERATOR_TOKEN"),
                      getattr(args, "apply", False), getattr(args, "note", ""))
        wanted = {i: [READ] for i in getattr(args, "read_asset", [])}
        if args.command in ("create", "add"):
            wanted.update({i: [READ, EXECUTE] for i in args.asset})
            if not wanted:
                parser.error("give at least one --asset or --read-asset")
        if args.command == "create":
            result = scope.create(args, wanted)
        elif args.command == "show":
            result = scope.show(args.app)
        elif args.command == "add":
            result = scope.change(args.app, wanted, set())
        else:
            result = scope.change(args.app, {}, set(args.asset))
    except (Failure, OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
