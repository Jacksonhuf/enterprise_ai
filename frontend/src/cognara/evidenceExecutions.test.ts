import assert from "node:assert/strict";
import test from "node:test";
import { evidenceExecutionIDs } from "./evidenceExecutions";

test("multiple evidence executions preserve order and deduplicate fallback", () => {
  assert.deepEqual(
    evidenceExecutionIDs({
      execution_id: "exec-2",
      execution_ids: ["exec-1", "exec-2", "exec-1", " ", "exec-3"],
    }),
    ["exec-1", "exec-2", "exec-3"],
  );
});

test("legacy messages fall back to the single execution id", () => {
  assert.deepEqual(
    evidenceExecutionIDs({ execution_id: "exec-legacy" }),
    ["exec-legacy"],
  );
});

test("messages without a valid execution return no evidence choices", () => {
  assert.deepEqual(
    evidenceExecutionIDs({
      execution_id: " ",
      execution_ids: ["", "  ", 42 as unknown as string],
    }),
    [],
  );
});
