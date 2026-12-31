import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { keepsDrawerOpen, NARROW_SHELL_QUERY, shellSection } from "./nav.ts";

test("shell sections follow the route", () => {
  assert.equal(shellSection("/"), "chat");
  assert.equal(shellSection("/assets/terms"), "assets");
  assert.equal(shellSection("/chat/a/b"), "recent");
  assert.equal(shellSection("/settings"), "settings");
});

test("drawer stays open only to reveal a submenu", () => {
  assert.equal(keepsDrawerOpen("/", "/assets", true), true);
  assert.equal(keepsDrawerOpen("/assets", "/data/sources", true), true);
  assert.equal(keepsDrawerOpen("/assets/terms", "/assets", true), false);
  assert.equal(keepsDrawerOpen("/assets", "/assets/terms", false), false);
  assert.equal(keepsDrawerOpen("/assets", "/", true), false);
  assert.equal(keepsDrawerOpen("/", "/recent", false), false);
});

test("narrow breakpoint matches the stylesheet", () => {
  const css = readFileSync(new URL("./styles.css", import.meta.url), "utf8");
  assert.ok(css.includes("@media " + NARROW_SHELL_QUERY));
});
