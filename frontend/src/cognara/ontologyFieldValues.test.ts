import assert from "node:assert/strict";
import { test } from "node:test";
import { fieldValueRows } from "./ontologyFieldValues";

test("changed-only view retains the exact marked entries, including duplicates", () => {
  const preview = { values: ["same", "same", "new"], total: 3, truncated: false, changed_indices: [1, 2] };
  assert.deepEqual(fieldValueRows(preview, false).map(row => row.changed), [false, true, true]);
  assert.deepEqual(fieldValueRows(preview, true), [
    { value: "same", index: 1, changed: true }, { value: "new", index: 2, changed: true },
  ]);
  assert.deepEqual(fieldValueRows({ ...preview, changed_indices: [] }, true), []);
});

test("changed-only view preserves previews when no complete markers are available", () => {
  for (const preview of [
    { values: ["visible"], total: 20, truncated: true },
    { values: ["visible"], total: 1, truncated: false },
  ]) {
    assert.deepEqual(fieldValueRows(preview, true), [{ value: "visible", index: 0, changed: false }]);
  }
});
