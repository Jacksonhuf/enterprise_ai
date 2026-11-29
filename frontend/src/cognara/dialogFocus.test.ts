import { test } from "node:test";
import assert from "node:assert/strict";
import { wrappedFocusIndex } from "./dialogFocus";

test("dialog focus wraps forward and backward", () => {
  assert.equal(wrappedFocusIndex(-1, 3, false), 0);
  assert.equal(wrappedFocusIndex(2, 3, false), 0);
  assert.equal(wrappedFocusIndex(0, 3, true), 2);
  assert.equal(wrappedFocusIndex(2, 3, true), 1);
  assert.equal(wrappedFocusIndex(0, 0, false), -1);
});
