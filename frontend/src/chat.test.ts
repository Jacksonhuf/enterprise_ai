import assert from "node:assert/strict";
import test from "node:test";
import { APIError } from "./api.ts";
import { chatFailure, evidenceView, executionRows, readAnswer, readHistory, resultView, statusOf } from "./chat.ts";

const msg = (status: string, result: unknown, extra = {}) => ({ id: "m1", role: "assistant", content: "答复", execution_id: "e1", result: { status, result }, ...extra });

test("history and stream parsing", () => {
  const page = readHistory({ data: [{ id: "m1", role: "user", content: "问" }], has_more: true, next_before_message_id: "m1" });
  assert.equal(page.messages[0].content, "问");
  assert.equal(page.before, "m1");
  const head = 'event: agent_query\ndata: {"message_id":"m2"}\n\nevent: answer\ndata: {"id":"m2","role":"assistant","content":"答","answer":{"kind":"business"}}\n\n';
  assert.equal(readAnswer(head), null);
  assert.equal(readAnswer(head + 'event: done\ndata: {"message_id":"m2","done":true}\n\n')?.content, "答");
});

test("outcomes stay distinct", () => {
  const labels = ["EMPTY", "PARTIAL", "FAILED", "DENIED", "UNAVAILABLE", "NOT_READY", "CONFLICT", "REJECTED", "FAILURE", "NO_MATCH"].map((s) => statusOf(s).label);
  assert.equal(new Set(labels).size, labels.length);
  assert.equal(statusOf("toString").label, "状态未知");
  assert.equal(chatFailure(new APIError(403, "TOOL_REJECTED", "x")).label, "无权访问");
  assert.equal(chatFailure(new APIError(503, "CAPABILITY_UNAVAILABLE", "x")).label, "服务故障");
  assert.equal(chatFailure(new APIError(504, "EXECUTION_TIMEOUT", "x")).label, "执行超时");
  assert.equal(chatFailure(new TypeError("x")).label, "连接中断");
});

test("rule and metric results", () => {
  assert.equal(resultView(msg("SUCCESS", { outcome: "UNKNOWN", value: "UNKNOWN" }))?.status.label, "无法判定");
  assert.equal(resultView(msg("SUCCESS", { outcome: "NOT_APPLICABLE" }))?.status.label, "不适用");
  assert.equal(resultView(msg("EMPTY", { value: null, reason: "UNKNOWN", unit: "%", row_count: 0 }))?.status.label, "结果未知");
  assert.equal(resultView(msg("EMPTY", { value: null, rows: [], detail: null }))?.status.label, "查无结果");
  assert.equal(resultView(msg("SUCCESS", { value: "0", reason: null, unit: "件" }))?.value, "0 件");
  assert.equal(resultView(msg("SUCCESS", { value: true, detail: {} }))?.value, "");
  const grouped = resultView(msg("SUCCESS", { unit: "%", rows: [{ dimensions: { d0: "甲" }, value: "50" }, { dimensions: { d0: "乙" }, value: null, reason: "UNKNOWN" }] }));
  assert.deepEqual(grouped?.table?.rows, [["甲", "50 %"], ["乙", "未知"]]);
});

test("collection coverage and paging", () => {
  const c2 = (total: number, coverage: string, more = false) => ({ has_more: more, page: { query_version: 2, grain: "SUBJECT", total, coverage } });
  const page = resultView(msg("PARTIAL", { columns: ["subject"], rows: [{ subject: "A" }], c2: c2(3, "COMPLETE", true) }));
  assert.equal(page?.status.label, "还有后续结果");
  assert.deepEqual(page?.table?.columns, ["对象"]);
  assert.match(page!.notes[0], /共 3 个对象/);
  assert.equal(resultView(msg("EMPTY", { columns: ["subject"], rows: [], c2: c2(0, "COMPLETE") }))?.status.label, "查无结果");
  assert.equal(resultView(msg("EMPTY", { columns: ["subject"], rows: [], c2: c2(0, "AUTHORIZED_ONLY") }))?.status.label, "可见范围内无结果");
  assert.equal(resultView(msg("SUCCESS", { columns: ["count"], rows: [{ count: "2" }], c2: c2(2, "AUTHORIZED_ONLY") }))?.value, "可见范围内 2 个对象");
});

test("execution rows", () => {
  const rows = executionRows(msg("SUCCESS", {}, {
    execution_id: "e2", execution_ids: ["e1", "e2"],
    tool_outcomes: [{ kind: "DISCOVERY", status: "NO_MATCH" }, { kind: "EXECUTION", status: "DENIED" }, { kind: "EXECUTION", status: "PARTIAL", execution_id: "e1" }, { kind: "EXECUTION", status: "SUCCESS", execution_id: "e2" }],
  }));
  assert.deepEqual(rows.map((r) => [r.executionId, r.status?.label]), [["", "无权访问"], ["e1", "结果不完整"], ["e2", "已完成"]]);
  assert.equal(executionRows({ id: "m", role: "assistant", content: "", tool_outcomes: [{ kind: "DISCOVERY", status: "NO_MATCH" }] })[0].status?.label, "未找到");
  const hidden = readHistory({ data: [msg("SUCCESS", {}, { content_redacted: true })] }).messages[0];
  assert.deepEqual(executionRows(hidden), []);
  const service = { type: "TABLE", columns: [{ name: "a" }], rows: [["1"]] };
  assert.equal(resultView(msg("SUCCESS", service))?.folded, true);
  assert.equal(resultView(msg("SUCCESS", service, { answer: { include_tool_table: true } }))?.folded, false);
});

test("evidence shows business fields of the same execution only", () => {
  const raw = {
    execution_id: "e1", status: "SUCCESS",
    actual_dependencies: [{ type: "ASSET", id: "internal-asset", version: "1.1" }],
    source_references: [{ source: "GOVERNED_C2", package: "订单与库存", as_of: "2026-04-02" }, { source: "ontoexec", package: "D/E execution evidence", as_of: "urn:x" }],
    calculation_basis: { steps: [{ ref: "rule.internal" }], limitations: ["仅供参考"] },
    redactions: [],
    business_evidence: {
      contract: "de.business-evidence/1.0", execution_id: "e1", status: "SUCCESS",
      answer: { type: "table", columns: [{ name: "物料" }], rows: [["芯片"]] },
      flow: [{ business_step: "新步骤", what: "读取", result: "完成", data_sources: [{ name: "库存", as_of: "2026-04-02" }] }],
      basis: { limits: ["仅供参考"] },
      atp_plan_comparison: { status: "NOT_APPLICABLE", type: null, columns: [], rows: [], summary: "不适用" },
    },
  };
  const view = evidenceView(raw, "e1")!;
  assert.equal(view.tables.length, 2);
  assert.equal(view.flow[0].title, "新步骤");
  assert.deepEqual(view.sources, ["订单与库存（业务时点 2026-04-02）"]);
  assert.deepEqual(view.limits, ["仅供参考"]);
  assert.doesNotMatch(JSON.stringify(view), /internal|ontoexec|urn:x/);
  assert.equal(evidenceView(raw, "e2"), null);
  raw.business_evidence.execution_id = "e9";
  assert.equal(evidenceView(raw, "e1")!.flow.length, 0);
});
