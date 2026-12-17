import { test } from "node:test";
import assert from "node:assert/strict";
import { replenishmentAnswer } from "./replenishmentAnswer";
import { messageClipboardText } from "./messageClipboard";
import type { Message } from "./types";

const message: Message = {
  id: "answer", session_id: "session", role: "assistant", created_at: "", is_completed: true,
  content: "SO1002目标350，有以下物料缺口。",
  result: {
    service_execution_id: "service-execution", status: "SUCCESS",
    service_ref: { service_id: "replenishment-gap", version: "v1.1" }, step_executions: [],
    result: {
      type: "TABLE", summary: "SO1002目标数量350，成品可用20，待产330。",
      columns: ["物料", "需求量", "当前可用", "原始缺口"].map(name => ({ name, data_type: "STRING" })),
      rows: [["芯片", "336.6", "60", "276.6"], ["电路板", "10", "10", "0.00"]],
    },
  },
};

test("verified replenishment returns limitation metadata and model content is copied first", () => {
  const view = replenishmentAnswer(message);
  assert.ok(view, "should return non-null for valid service result");
  assert.match(view.limitation, /替代料/);
  const copied = messageClipboardText(message, view);
  // Model content is always first
  assert.ok(copied.startsWith("SO1002目标350"), "model content must be first in clipboard");
  assert.match(copied, /芯片\t336\.6\t60\t276\.6/);
  assert.match(copied, /口径与限制/);
});

test("context completeness note from model answer is passed through to clipboard", () => {
  const noted: Message = {
    ...message,
    content:
      "说明文字。\n\n" +
      "关于数据完整性的提示：该资产当前可读取的定义内容只覆盖部分模型结构，缺少其他内容类别。\n\n" +
      "其他正文。",
  };
  const view = replenishmentAnswer(noted);
  assert.match(view?.contextNote ?? "", /完整性/);
  const copied = messageClipboardText(noted, view);
  assert.match(copied, /上下文范围/);
  assert.match(copied, /缺少其他内容类别/);
});

test("a context limitation phrased as partial visibility is retained", () => {
  const noted: Message = {
    ...message,
    content:
      "说明文字。\n\n" +
      "资产上下文方面存在两点限制，需提醒：模型结构为部分可见，且本次并未返回更深层内容。\n\n" +
      "其他正文。",
  };
  const view = replenishmentAnswer(noted);
  assert.match(view?.contextNote ?? "", /资产上下文方面存在两点限制/);
  const copied = messageClipboardText(noted, view);
  assert.match(copied, /上下文范围/);
});

test("structured A4 context summary renders a deterministic business note", () => {
  const noted: Message = {
    ...message,
    context_summaries: [{
      asset_id: "a".repeat(32),
      completeness: "LIMITED",
      content_families: ["B1"],
      missing_content_families: ["B2", "B3", "C1"],
      limits: ["LOCAL_STRUCTURE"],
      truncated: true,
    }],
  };
  const view = replenishmentAnswer(noted);
  assert.match(view?.contextNote ?? "", /已提供：业务语义模型/);
  assert.match(view?.contextNote ?? "", /未随上下文提供：业务运营资产、业务推理与行动资产、数据资源/);
  assert.match(view?.contextNote ?? "", /模型结构仅部分可见/);
  assert.match(view?.contextNote ?? "", /上下文已按预算截断/);
  const copied = messageClipboardText(noted, view);
  assert.match(copied, /上下文范围/);
});

test("non-replenishment messages and unverified or malformed results return null", () => {
  const result = message.result!;
  const table = result.result!;
  for (const item of [
    { ...message, role: "user" } as const,
    { ...message, result: undefined },
    { ...message, content_redacted: true },
    { ...message, result: { ...result, status: "PARTIAL" } } as const,
    { ...message, result: { ...result, service_ref: { service_id: "other", version: "v1" } } },
    { ...message, result: { ...result, result: { ...table, rows: [["芯片", "1", "2", "未知"]] } } },
  ]) assert.equal(replenishmentAnswer(item), null);
});

test("replenishmentAnswer is question-agnostic: always returns structured metadata for valid service result", () => {
  // The function no longer inspects the user's question. The LLM decides
  // whether to call a tool; the frontend shows the model's content regardless.
  // For every type of user question, if the service returned a valid table the
  // auxiliary metadata is available (limitation + contextNote).
  const view = replenishmentAnswer(message);
  assert.ok(view, "valid replenishment result always yields metadata");
  assert.match(view.limitation, /替代料/);
});
