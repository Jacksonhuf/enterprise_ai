import { test } from "node:test";
import assert from "node:assert/strict";
import {
  compactNavigationActive,
  compactNavigationItems,
} from "./compactNavigation";

test("compact navigation follows build and administrator permissions", () => {
  assert.deepEqual(
    compactNavigationItems(false, false).map((item) => item.label),
    ["应用"],
  );
  assert.deepEqual(
    compactNavigationItems(true, false).map((item) => item.label),
    ["应用", "认知资产", "认知服务", "应用管理"],
  );
  assert.deepEqual(
    compactNavigationItems(true, true).map((item) => item.label),
    ["应用", "认知资产", "认知服务", "应用管理", "治理"],
  );
});

test("compact navigation marks nested application and build routes", () => {
  const items = compactNavigationItems(true, true);
  const applications = items.find((item) => item.label === "应用")!;
  const build = items.find((item) => item.label === "应用管理")!;
  assert.equal(
    compactNavigationActive("/apps/channel-replenishment/chat/session-1", applications),
    true,
  );
  assert.equal(
    compactNavigationActive(
      "/build/apps/channel-replenishment/edit",
      build,
    ),
    true,
  );
});

test("compact governance remains current across every governance section", () => {
  const governance = compactNavigationItems(true, true).find(
    (item) => item.label === "治理",
  )!;
  for (const path of [
    "/governance/operations",
    "/governance/access",
    "/governance/audit",
  ]) {
    assert.equal(compactNavigationActive(path, governance), true);
  }
});

test("compact navigation does not use loose path prefixes", () => {
  const assets = compactNavigationItems(true, false).find(
    (item) => item.label === "认知资产",
  )!;
  assert.equal(compactNavigationActive("/assets", assets), true);
  assert.equal(compactNavigationActive("/assets-archive", assets), false);
});
