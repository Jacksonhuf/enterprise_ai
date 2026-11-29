import { test } from "node:test";
import assert from "node:assert/strict";
import { messageClipboardText } from "./messageClipboard";

test("message clipboard keeps text when there is no structured result", () => {
  assert.equal(
    messageClipboardText({ content: "请补充订单与目标数量。" }),
    "请补充订单与目标数量。",
  );
});

test("message clipboard appends structured rows as TSV", () => {
  assert.equal(
    messageClipboardText({
      content: "SO1002 分析完成。",
      result: {
        result: {
          columns: [{ name: "物料" }, { name: "原始缺口" }],
          rows: [
            ["芯片", "276.6"],
            ["电路板", 13.3],
          ],
        },
      },
    }),
    "SO1002 分析完成。\n\n结果表\n物料\t原始缺口\n芯片\t276.6\n电路板\t13.3",
  );
});

test("message clipboard normalizes tabs and newlines inside cells", () => {
  assert.equal(
    messageClipboardText({
      content: "说明",
      result: {
        result: {
          columns: [{ name: "名称" }],
          rows: [["第一行\n第二行\t附注"]],
        },
      },
    }),
    "说明\n\n结果表\n名称\n第一行 第二行 附注",
  );
});

test("message clipboard ignores incomplete table projections", () => {
  assert.equal(
    messageClipboardText({
      content: "说明",
      result: { result: { columns: [{ name: "名称" }], rows: [] } },
    }),
    "说明",
  );
});
