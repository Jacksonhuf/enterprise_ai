#!/usr/bin/env python3
"""Smoke the F/G execution chain on the compiled development host.

A4, D and the model are loopback fixtures. The D fixture asks G1 before every
execution and evidence read. A pass shows F/G wiring only and is no evidence
for real A4, D or model behavior. --serve keeps the stack up for manual checks.
"""
import argparse
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCOPE = Path(__file__).with_name("fg-app-scope.py")
spec = importlib.util.spec_from_file_location("fg_app_scope", SCOPE)
scope = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(scope)

MODEL, METRIC, RULE, LATER, IDLE = (c * 32 for c in "abcde")
CURSOR = "2." + "f" * 64
WINDOW = {"period": "DAY", "start": "2026-01-01", "end": "2027-01-01", "fixed_parameters": [],
          "dimensions": [{"key": "d0", "label": "工厂", "datatype": "string"}],
          "groups": [[], ["d0"]], "filters": ["d0"], "operators": ["eq", "in"]}
METRIC_INPUTS = {"input_status": "DESCRIBED", "window": WINDOW,
                 "parameters": [{"name": "start", "datatype": "date"}, {"name": "end", "datatype": "date"}]}
ASSETS = {
    MODEL: ("B1_MODEL", "供应链模型", "COMPATIBLE", {"definition": "采购订单与工厂"}),
    METRIC: ("B2_METRIC", "采购订购件数", "COMPATIBLE", METRIC_INPUTS),
    RULE: ("B2_RULE", "采购量达标", "COMPATIBLE",
           {"input_status": "DESCRIBED", "parameters": [{"name": "plant", "datatype": "string"}]}),
    LATER: ("B2_METRIC", "新增到货件数", "COMPATIBLE", METRIC_INPUTS),
    IDLE: ("B2_METRIC", "未就绪指标", "NOT_READY", METRIC_INPUTS),
}


def month(n):
    return {"start": f"2026-{n:02d}-01", "end": f"2026-{n + 1:02d}-01"}


def metric(asset=METRIC, n=6, **extra):
    return ("cognitive_execute", dict(asset_id=asset, parameters=month(n), **extra))


def rule(plant):
    return ("cognitive_execute_task", {"asset_id": RULE, "capability_type": "BASIC_RULE",
                                       "payload": {"inputs": {"plant": plant}}})


def query(obj, **extra):
    return ("cognitive_execute_relational", dict(asset_id=MODEL, object_item="urn:fixture:" + obj, **extra))


def discover(text):
    return ("cognitive_discover_assets", {"query": text})


# keyword -> (tool calls, answer)
SCRIPTS = {
    "分组": ([discover("采购订购件数"), ("cognitive_get_asset_context", {"asset_id": METRIC}),
              metric(dimensions=["d0"])], "六月各工厂的采购订购件数见下表。"),
    "合计": ([metric()], "六月采购订购件数合计 120 件。"),
    "未知": ([metric(n=5)], "五月缺少必要数据，无法得出订购件数。"),
    "达标": ([rule("北厂")], "北厂的采购量满足要求。"),
    "无法判定": ([rule("西厂")], "现有数据不足以判断西厂是否达标。"),
    "列表": ([query("Order", limit=2)], "这里列出前两张采购订单。"),
    "翻页": ([query("Order", limit=2), "next"], "已取完全部采购订单。"),
    "计数": ([query("Visible", operation="COUNT")], "可见范围内有 3 张采购订单。"),
    "查无": ([query("Nothing")], "没有符合条件的采购订单。"),
    "拒绝": ([metric(n=4)], "当前账户无权读取这部分数据。"),
    "冲突": ([query("Stale")], "查询依据已变化，请重新查询。"),
    "失败": ([metric(n=3)], "这次计算没有成功。"),
    "故障": ([metric(LATER, n=2)], "不会出现。"),
    "未就绪": ([metric(IDLE)], "这项指标暂时不能执行。"),
    "找不到": ([discover("不存在的内容")], "没有找到相关内容。"),
    "新增": ([discover("新增到货件数"), metric(LATER)], "已处理新增到货件数的查询。"),
    "中断": ([metric(dimensions=["d0"]), query("Order", limit=2)], "已找回中断前的结果。"),
    "两项": ([metric(), rule("北厂")], "六月合计 120 件，北厂达标。"),
}


class Fixture(BaseHTTPRequestHandler):
    base = token = ""
    executions, by_key, dispatched, interrupted = {}, {}, [], []

    def log_message(self, *_args):
        pass

    def reply(self, body, status=200):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def error(self, status, code):
        self.reply({"error": {"code": code, "message": code, "retryable": False}}, status)

    def allowed(self, kind, resource, action):
        req = urllib.request.Request(self.base + "/internal/v1/authorization/check", json.dumps(
            {"action": action, "resource": {"type": kind, "id": resource}}).encode(), {
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json",
            "X-Delegation-Token": self.headers["X-Delegation-Token"]})
        with urllib.request.urlopen(req, timeout=10) as reply:
            return json.load(reply)["decision"] == "ALLOW"

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        params = dict(urllib.parse.parse_qsl(url.query))
        parts = url.path.strip("/").split("/")
        if url.path == "/api/a4/assets":
            text = params.get("query", "")
            items = [{"asset_id": i, "kind": k, "name": n, "status": "EFFECTIVE",
                      "version": {"package_version": "1.0.0", "activation_revision": 1}}
                     for i, (k, n, _, _) in ASSETS.items() if text in n]
            return self.reply({"items": items, "status": "MATCHES" if items else "NO_MATCH"})
        if parts[:3] == ["api", "a4", "assets"] and parts[3] in ASSETS:
            asset = parts[3]
            kind, name, ready, _ = ASSETS[asset]
            return self.reply({"level": params.get("level"), "asset": {
                "asset_id": asset, "kind": kind, "name": name, "status": "EFFECTIVE",
                "version": {"package_version": "1.0.0", "activation_revision": 1}},
                "professional": {"object_id": "o", "definition_digest": "a" * 64},
                "execution": {"status": ready, "references": {"config_ref": {
                    "key": {"asset_id": asset, "mapping_id": "m"}, "revision": 1, "digest": "b" * 64}}}})
        if parts[:3] == ["internal", "v1", "executions"] and parts[-1] == "evidence":
            done = self.executions.get(parts[3])
            if not done:
                return self.error(404, "ASSET_UNAVAILABLE")
            if not self.allowed("EXECUTION", parts[3], "evidence.read"):
                return self.error(403, "AUTHORIZATION_DENIED")
            return self.reply(self.evidence(done))
        self.error(404, "ASSET_UNAVAILABLE")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/v1/chat/completions":
            return self.model(body)
        if self.path == "/api/a4/context-bundle":
            asset = body["references"][0]["asset_id"]
            kind, name, _, content = ASSETS[asset]
            ref = {"asset_id": asset, "exact": {"version": "1", "digest": "b" * 64, "activation_revision": 1}}
            return self.reply({"contract_revision": body.get("contract_revision"), "status": "OK", "view": "CONSUMER",
                               "level": body["level"], "primary": [ref], "relations": [], "followup": [],
                               "contents": [{"reference": ref, "roles": ["PRIMARY"], "label": name, "untrusted": True,
                                             "asset_kind": kind, "content": content}],
                               "completeness": "COMPLETE", "limits": [], "warnings": [],
                               "scope": [{"asset_id": asset, "steps": [], "perspectives": []}],
                               "dependency_coverage": "COVERED", "execution_readiness": "UNKNOWN"})
        if self.path == "/internal/v1/executions":
            return self.execute(body)
        if self.path == "/internal/v1/execution-requests/lookup":
            done = self.by_key.get(body["idempotency_key"])
            if not done:
                return self.reply({"operation": body["operation"], "state": "UNKNOWN"})
            return self.reply({"operation": body["operation"], "state": "COMPLETED",
                               "execution_id": done["execution_id"], "execution_result": done})
        self.error(404, "ASSET_UNAVAILABLE")

    def execute(self, body):
        asset, payload = body["target"]["asset_id"], body["payload"]
        if not self.allowed("ASSET", asset, "execution.invoke"):
            return self.error(403, "AUTHORIZATION_DENIED")
        self.dispatched.append(body)
        out = {"execution_id": "exe_" + secrets.token_hex(8), "status": "SUCCESS"}
        if body["capability_type"] == "BASIC_RULE":
            outcome = "SATISFIED" if payload["inputs"]["plant"] == "北厂" else "UNKNOWN"
            out["result"] = {"outcome": outcome, "value": outcome, "row_count": 1}
        elif body["capability_type"] == "BASIC_METRIC":
            n = int(payload["parameters"]["start"][5:7])
            if n == 4:
                return self.error(403, "AUTHORIZATION_DENIED")
            if n == 2:
                return self.error(503, "EXECUTION_ERROR")
            if n == 3:
                out.update(status="FAILED", result=None, error={"code": "EXECUTION_ERROR"})
            elif n == 5:
                out.update(status="EMPTY", result={"value": None, "unit": "件", "reason": "UNKNOWN", "row_count": 0})
            elif payload.get("dimensions"):
                rows = [{"dimensions": {"d0": "北厂"}, "value": "80", "reason": None},
                        {"dimensions": {"d0": "南厂"}, "value": "40", "reason": None}]
                out["result"] = {"rows": rows, "unit": "件", "row_count": 2}
            else:
                out["result"] = {"value": "120", "unit": "件", "reason": None, "row_count": 1}
        else:
            q = payload["query_ir"]["query"]
            obj = q["object_item"].rsplit(":", 1)[1]
            if obj == "Stale":
                return self.error(409, "VERSION_INCOMPATIBLE")
            columns, coverage, cursor, total = ["subject"], "COMPLETE", None, 3
            rows = [{"subject": f"PO-100{i}"} for i in (1, 2, 3)]
            if obj == "Visible":
                columns, rows, coverage = ["count"], [{"count": "3"}], "AUTHORIZED_ONLY"
            elif obj == "Nothing":
                rows, total, out["status"] = [], 0, "EMPTY"
            elif q.get("cursor") == CURSOR:
                rows = rows[2:]
            else:
                rows, cursor = rows[:2], CURSOR
                out.update(status="PARTIAL", partial_reason="more rows")
            out["result"] = {"rows": rows, "row_count": len(rows), "columns": columns, "c2": {
                "config": payload["query_ir"]["config"], "reads": [{"scope_ref": "fixture-scope"}],
                "has_more": bool(cursor), "page": {"query_version": 2, "grain": "SUBJECT", "total": total,
                                                   "coverage": coverage, "query_digest": "c" * 64, "next_cursor": cursor}}}
        self.executions[out["execution_id"]] = dict(out, asset=asset)
        self.by_key[self.headers["Idempotency-Key"]] = out
        self.reply(out)

    def evidence(self, done):
        name, result = ASSETS[done["asset"]][1], done["result"] or {}
        rows = [[r["dimensions"]["d0"], r["value"]] for r in result.get("rows", []) if "dimensions" in r]
        rows = rows or [[name, str(result.get("value", len(result.get("rows", []))))]]
        return {"execution_id": done["execution_id"], "status": done["status"], "redactions": [],
                "actual_dependencies": [{"type": "ASSET", "id": done["asset"], "version": "1.0.0"}],
                "source_references": [{"source": "GOVERNED_C2", "package": "采购订单", "as_of": "2026-07-01"}],
                "calculation_basis": {"steps": [{"ref": "internal.fixture.ref"}], "limitations": []},
                "business_evidence": {
                    "contract": "de.business-evidence/1.0", "execution_id": done["execution_id"], "status": done["status"],
                    "answer": {"type": "table", "columns": [{"name": "项目"}, {"name": "结果"}], "rows": rows},
                    "flow": [{"business_step": "读取业务资料", "what": "读取统计期内的采购订单", "why": "确认统计范围",
                              "result": "已取得授权范围内的订单", "data_sources": [{"name": "采购订单", "as_of": "2026-07-01"}]},
                             {"business_step": "形成业务结论", "what": f"按正式口径得出{name}", "result": "计算完成"}],
                    "basis": {"limits": ["夹具数据，仅用于界面检查"]}}}

    def model(self, body):
        messages = body["messages"]
        last = max(i for i, m in enumerate(messages) if m["role"] == "user")
        text = messages[last]["content"]
        text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
        results = [m["content"] for m in messages[last:] if m["role"] == "tool"]
        calls, answer = next((v for k, v in SCRIPTS.items() if k in text), ([], "收到。"))
        if len(results) < len(calls) and body.get("tools"):
            call = calls[len(results)]
            if call == "next":
                call = ("cognitive_execute_relational",
                        {"asset_id": MODEL, "continue_from": json.loads(results[-1])["execution_id"]})
            delta, finish = {"tool_calls": [{"index": 0, "id": f"call-{len(results)}", "type": "function", "function": {
                "name": call[0], "arguments": json.dumps(call[1], ensure_ascii=False)}}]}, "tool_calls"
        elif "中断" in text and body.get("tools"):
            return self.error(400, "fixture_model_failure")
        elif "中断" in text:
            self.interrupted.append(json.dumps(messages, ensure_ascii=False))
            delta, finish = {"content": answer}, "stop"
        else:
            delta, finish = {"content": json.dumps({"version": 1, "kind": "business", "markdown": answer,
                                                    "include_tool_table": False}, ensure_ascii=False)}, "stop"
        chunk = json.dumps({"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]})
        raw = f"data: {chunk}\n\ndata: [DONE]\n\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    fixture = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    threading.Thread(target=fixture.serve_forever, daemon=True).start()
    port = args.port or free_port()
    upstream = f"http://127.0.0.1:{fixture.server_port}"
    Fixture.base, Fixture.token = f"http://127.0.0.1:{port}", secrets.token_hex(16)
    env = dict(os.environ, ABC_BASE_URL=upstream, COGNARA_SERVICE_TOKEN=Fixture.token, SSRF_WHITELIST="127.0.0.1",
               COGNARA_A4_CONTEXT_VERSION="2", COGNARA_SEMANTIC_QUERY_VERSION="2", FIXTURE_MODEL_KEY="fixture",
               COGNARA_OPERATOR_TOKEN="demo-engineer", COGNARA_ADMIN_TOKEN="demo-admin", COGNARA_RUNNER_TOKEN="demo-user")
    with tempfile.TemporaryDirectory(prefix="fg-execution-") as tmp:
        tmp = Path(tmp)
        (tmp / "models.json").write_text(json.dumps([{"id": "fixture-model", "name": "fixture", "model": "fixture",
                                                      "base_url": upstream + "/v1", "api_key_env": "FIXTURE_MODEL_KEY"}]))
        with open(tmp / "host.log", "w+") as log:
            host = subprocess.Popen([str(Path(args.binary).resolve()), "--demo", "--port", str(port),
                                     "--cognitive-url", upstream, "--model-config", str(tmp / "models.json"),
                                     "--data", str(tmp / "state.json")], env=env, stdout=log, stderr=log)
            try:
                user = scope.Client(Fixture.base, "demo-user")
                for _ in range(200):
                    try:
                        user.call("/ready")
                        break
                    except scope.Failure:
                        if host.poll() is not None:
                            raise
                        time.sleep(0.1)

                def manage(*argv, ok=True):
                    done = subprocess.run([sys.executable, str(SCOPE), "--base", Fixture.base, *argv],
                                          env=env, capture_output=True, text=True)
                    assert (done.returncode == 0) == ok, (argv, done.stdout, done.stderr)
                    return json.loads(done.stdout) if ok and argv[0] != "run" else done

                app = check(manage, user, tmp)
                if args.serve:
                    manage("add", "--app", app, "--asset", METRIC, "--apply")
                    print(f"serving {Fixture.base} app {app}; questions: {' '.join(SCRIPTS)}", flush=True)
                    host.wait()
            except BaseException:
                log.seek(0)
                print(log.read()[-3000:], file=sys.stderr)
                raise
            finally:
                host.terminate()
                host.wait(timeout=10)


def check(manage, user, tmp):
    create = ["create", "--name", "执行链联调", "--model", "fixture-model", "--user", "demo-user"]
    for asset in (MODEL, METRIC, RULE, IDLE):
        create += ["--asset", asset]
    assert manage(*create)["applied"] is False
    manage("create", "--name", "x", "--model", "validation-only", "--asset", METRIC, ok=False)
    app = manage(*create, "--apply")["app_id"]
    manage(*create, ok=False)
    print("PASS create: preview, grants, release and user access")

    def ask(question):
        session = user.api(f"/apps/{app}/sessions", {})["session_id"]
        return session, scope.read_answer(user.call(f"/api/v1/agent-chat/{session}", {"query": question}))

    def evidence(session, answer, execution):
        return user.api(f"/evidence/{execution}?session_id={session}&message_id={answer['id']}")

    expected = {"分组": "SUCCESS", "合计": "SUCCESS", "未知": "EMPTY", "达标": "SUCCESS", "无法判定": "SUCCESS",
                "列表": "PARTIAL", "计数": "SUCCESS", "查无": "EMPTY", "拒绝": "DENIED", "冲突": "CONFLICT",
                "失败": "FAILED", "未就绪": "NOT_READY", "找不到": "NO_MATCH"}
    for question, status in expected.items():
        session, answer = ask(question)
        assert [o["status"] for o in answer.get("tool_outcomes", [])] == [status], (question, answer)
        stored = user.call(f"/api/v1/messages/{session}/load")["data"][-1]
        assert stored["tool_outcomes"] == answer["tool_outcomes"]
        assert CURSOR not in json.dumps(stored) and "fixture-scope" not in json.dumps(stored)
    assert Fixture.dispatched[0]["payload"]["dimensions"] == ["d0"]
    _, answer = ask("新增")
    assert [o["status"] for o in answer["tool_outcomes"]] == ["NO_MATCH", "DENIED"], answer
    print(f"PASS outcomes: {len(expected)} cases recorded and persisted")

    _, answer = ask("翻页")
    assert [o["status"] for o in answer["tool_outcomes"]] == ["PARTIAL", "SUCCESS"], answer
    assert Fixture.dispatched[-1]["payload"]["query_ir"]["query"]["cursor"] == CURSOR
    session, answer = ask("两项")
    for execution in answer["execution_ids"]:
        assert evidence(session, answer, execution)["execution_id"] == execution
    print("PASS paging and evidence for every execution of a turn")

    session = user.api(f"/apps/{app}/sessions", {})["session_id"]
    try:
        user.call(f"/api/v1/agent-chat/{session}", {"query": "中断"})
        raise AssertionError("model failure produced an answer")
    except scope.Failure:
        pass
    sent = len(Fixture.dispatched)
    assert user.call(f"/api/v1/sessions/{session}/recover", {})["state"] == "COMPLETED"
    answer = user.call(f"/api/v1/messages/{session}/load")["data"][-1]
    assert len(Fixture.dispatched) == sent
    assert [o["status"] for o in answer["tool_outcomes"]] == ["SUCCESS", "PARTIAL"], answer
    assert "dimensions" in Fixture.interrupted[-1]
    for text in (Fixture.interrupted[-1], json.dumps(answer)):
        assert CURSOR not in text and "fixture-scope" not in text
    evidence(session, answer, answer["execution_ids"][0])
    print("PASS recovery keeps outcomes and hides the cursor")

    owner = scope.Client(Fixture.base, "demo-engineer")
    before = owner.api(f"/apps/{app}")["draft"]
    manage("add", "--app", app, "--asset", LATER)
    assert owner.api(f"/apps/{app}")["draft"] == before
    manage("add", "--app", app, "--asset", "9" * 32, "--apply", ok=False)
    manage("add", "--app", app, "--asset", LATER, "--apply")
    after = owner.api(f"/apps/{app}")["draft"]
    assert after["model_prompt"] == before["model_prompt"]
    assert after["capability_refs"]["tool_names"] == before["capability_refs"]["tool_names"]
    (tmp / "cases.json").write_text(json.dumps([{"id": "T01", "question": "新增"}]))
    manage("run", "--app", app, "--cases", str(tmp / "cases.json"), "--out", str(tmp / "out.json"))
    record = json.loads((tmp / "out.json").read_text())["records"][0]
    assert record["executions"][0]["evidence"]["status"] == "SUCCESS", record
    print("PASS add: new asset executes with unchanged prompt and tools")

    manage("remove", "--app", app, "--asset", METRIC, "--apply")
    shown = manage("show", "--app", app)
    assert METRIC not in [a["asset_id"] for a in shown["assets"]] and not shown["granted_outside_release"], shown
    try:
        evidence(session, answer, answer["execution_ids"][0])
        raise AssertionError("evidence stayed readable after removal")
    except scope.Failure as err:
        assert err.status in (403, 404), err
    assert user.call(f"/api/v1/messages/{session}/load")["data"][-1].get("content_redacted")
    print("PASS remove: grants revoked and earlier evidence closed")

    session = user.api(f"/apps/{app}/sessions", {})["session_id"]
    try:
        user.call(f"/api/v1/agent-chat/{session}", {"query": "故障"})
        raise AssertionError("provider failure produced an answer")
    except scope.Failure:
        pass
    return app


if __name__ == "__main__":
    main()
