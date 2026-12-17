import { test } from "node:test";
import assert from "node:assert/strict";
import { replenishmentAnswer } from "./replenishmentAnswer";
import { messageClipboardText } from "./messageClipboard";
import type { Message } from "./types";

const message: Message = {
  id: "answer", session_id: "session", role: "assistant", created_at: "", is_completed: true,
  content: "**模型原文** | 另一张表 |",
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

test("verified replenishment renders one result and copies the display rather than raw model Markdown", () => {
  const view = replenishmentAnswer(message);
  assert.equal(view?.conclusion, "已核对 2 种物料，其中 1 种有原始缺口。");
  assert.match(view?.basis ?? "", /待产330/);
  const copied = messageClipboardText(message, view);
  assert.match(copied, /芯片\t336\.6\t60\t276\.6/);
  assert.match(copied, /口径与限制/);
  assert.doesNotMatch(copied, /模型原文|另一张表/);
});

test("context completeness note from the model answer is visible to copy without copying raw Markdown", () => {
  const noted: Message = {
    ...message,
    content:
      "**模型原文** | 另一张表 |\n\n" +
      "关于数据完整性的提示：该资产当前可读取的定义内容只覆盖部分模型结构，缺少其他内容类别。\n\n" +
      "其他正文。",
  };
  const view = replenishmentAnswer(noted);
  assert.match(view?.contextNote ?? "", /完整性/);
  const copied = messageClipboardText(noted, view);
  assert.match(copied, /上下文范围/);
  assert.match(copied, /缺少其他内容类别/);
  assert.doesNotMatch(copied, /模型原文|另一张表/);
});

test("a context limitation phrased as partial visibility is retained", () => {
  const noted: Message = {
    ...message,
    content:
      "**模型原文** | 另一张表 |\n\n" +
      "资产上下文方面存在两点限制，需提醒：模型结构为部分可见，且本次并未返回更深层内容。\n\n" +
      "其他正文。",
  };
  const view = replenishmentAnswer(noted);
  assert.match(view?.contextNote ?? "", /资产上下文方面存在两点限制/);
  const copied = messageClipboardText(noted, view);
  assert.match(copied, /上下文范围/);
  assert.doesNotMatch(copied, /模型原文|另一张表/);
});

test("structured A4 context summary renders a deterministic business note", () => {
  const noted: Message = {
    ...message,
    content: "**模型原文** | 另一张表 |",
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
  assert.doesNotMatch(copied, /模型原文|另一张表/);
});

test("non-replenishment messages and unverified or malformed results keep their existing presentation", () => {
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

test("meta follow-ups keep the model explanation instead of repeating the structured gap result", () => {
  for (const question of [
    "这是什么意思：本次资产上下文范围：已提供：业务语义模型；未随上下文提供：业务运营资产、业务推理与行动资产、数据资源。",
    "查看本次计算的来源与限制",
    "为什么芯片缺口会这样",
  ]) {
    assert.equal(replenishmentAnswer(message, question), null, question);
  }
});

test("a calculation request that mentions the asset context still uses the structured result", () => {
  const view = replenishmentAnswer(
    message,
    "SO1002需求增加到350后，有多少物料缺口？请先读取资产上下文再计算。",
  );
  assert.equal(view?.conclusion, "已核对 2 种物料，其中 1 种有原始缺口。");
});
