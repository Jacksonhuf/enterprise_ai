import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const css = readFileSync(new URL("./styles.css", import.meta.url), "utf8");
const rule = (selector: string) => {
  const start = css.indexOf("\n" + selector + " {");
  assert.ok(start >= 0, selector);
  return css.slice(start, css.indexOf("}", start));
};

test("recent sessions fill the sidebar and scroll only when space runs out", () => {
  const recent = rule(".recent");
  assert.ok(!recent.includes("max-height"));
  assert.ok(recent.includes("flex: 1 1 auto") && recent.includes("overflow: auto"));
});

test("asset submenu leaves room for recent sessions", () => {
  const capped = rule(".sidebar-nav:has(> .subnav:not(.subnav-plain)) > .recent");
  assert.ok(capped.includes("flex: 0 1 auto"));
});
