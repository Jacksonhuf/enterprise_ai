import test from "node:test";
import assert from "node:assert/strict";
import {
  buildGrantSubjectOptions,
  normalizeDirectorySubjects,
  resolveDirectorySubjectLabel,
} from "./governanceSubjects";

test("normalizeDirectorySubjects filters invalid items and deduplicates ids", () => {
  const rows = normalizeDirectorySubjects([
    { id: "corp-alice", name: "陈晓", status: "启用" },
    { id: "corp-alice", name: "重复陈晓", status: "启用" },
    { id: "corp-bob", name: "", status: "停用" },
    { id: "", name: "无效" },
    null,
  ]);
  assert.deepEqual(rows, [
    { id: "corp-alice", name: "陈晓", status: "启用" },
    { id: "corp-bob", name: "corp-bob", status: "停用" },
  ]);
});

test("buildGrantSubjectOptions excludes disabled subjects and never falls back to demo accounts", () => {
  const users = [
    { id: "corp-alice", name: "陈晓", status: "启用" },
    { id: "corp-disabled", name: "离职账号", status: "停用" },
    { id: "corp-suspended", name: "挂起账号", status: "DISABLED" },
  ];
  const groups = [
    { id: "supply-east", name: "华东供应链组", status: "启用" },
    { id: "legacy-group", name: "停用组", status: "停用" },
  ];
  const apps = [
    { app_id: "channel-replenishment", draft: { basic: { name: "渠道补货助手" } } },
  ];

  assert.deepEqual(buildGrantSubjectOptions("USER", apps, users, groups), [
    { label: "陈晓 (corp-alice)", value: "corp-alice" },
  ]);
  assert.deepEqual(buildGrantSubjectOptions("GROUP", apps, users, groups), [
    { label: "华东供应链组 (supply-east)", value: "supply-east" },
  ]);
  assert.deepEqual(buildGrantSubjectOptions("APPLICATION", apps, users, groups), [
    { label: "渠道补货助手", value: "channel-replenishment" },
  ]);

  // Empty directory returns empty options rather than hardcoded demo accounts.
  assert.deepEqual(buildGrantSubjectOptions("USER", apps, [], []), []);
  assert.deepEqual(buildGrantSubjectOptions("GROUP", apps, [], []), []);
});

test("resolveDirectorySubjectLabel resolves live directory user and group names", () => {
  const users = [{ id: "corp-alice", name: "陈晓", status: "启用" }];
  const groups = [{ id: "supply-east", name: "华东供应链组", status: "启用" }];
  assert.equal(resolveDirectorySubjectLabel("corp-alice", users, groups), "陈晓");
  assert.equal(resolveDirectorySubjectLabel("supply-east", users, groups), "华东供应链组");
  assert.equal(resolveDirectorySubjectLabel("demo-user", users, groups), undefined);
});
