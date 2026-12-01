import assert from "node:assert/strict";
import test from "node:test";

import { nextRovingIndex } from "./rovingFocus";

test("roving focus wraps and supports boundary keys", () => {
  assert.equal(nextRovingIndex(0, 3, "ArrowDown"), 1);
  assert.equal(nextRovingIndex(2, 3, "ArrowDown"), 0);
  assert.equal(nextRovingIndex(0, 3, "ArrowUp"), 2);
  assert.equal(nextRovingIndex(1, 3, "Home"), 0);
  assert.equal(nextRovingIndex(1, 3, "End"), 2);
});

test("roving focus handles missing and stale active elements", () => {
  assert.equal(nextRovingIndex(-1, 3, "ArrowDown"), 0);
  assert.equal(nextRovingIndex(-1, 3, "ArrowUp"), 2);
  assert.equal(nextRovingIndex(9, 3, "ArrowDown"), 0);
  assert.equal(nextRovingIndex(0, 0, "ArrowDown"), null);
});
