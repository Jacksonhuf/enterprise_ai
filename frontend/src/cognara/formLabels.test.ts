import { test } from "node:test";
import assert from "node:assert/strict";
import { normalizeFormLabel } from "./formLabels";

test("form labels remove required markers and normalize whitespace", () => {
  assert.equal(normalizeFormLabel("  * 时区  "), "时区");
  assert.equal(normalizeFormLabel("界面\n 密度 *"), "界面 密度");
  assert.equal(normalizeFormLabel(null), "");
  assert.equal(normalizeFormLabel(undefined), "");
});
