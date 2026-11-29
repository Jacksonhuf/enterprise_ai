import { test } from "node:test";
import assert from "node:assert/strict";
import {
  RECENT_APPLICATIONS_KEY,
  RECENT_APPLICATIONS_LIMIT,
  forgetRecentApplication,
  parseRecentApplications,
  readRecentApplications,
  rememberRecentApplication,
  type RecentApplicationStorage,
} from "./recentApplications";

function memoryStorage(initial: Record<string, string> = {}): RecentApplicationStorage {
  const values = new Map(Object.entries(initial));
  return {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => {
      values.set(key, value);
    },
  };
}

test("recent applications reject corrupt or untrusted stored rows", () => {
  assert.deepEqual(parseRecentApplications("{"), []);
  assert.deepEqual(
    parseRecentApplications(JSON.stringify([
      null,
      { app_id: "../secret", name: "invalid" },
      { app_id: "safe-app", name: "  Safe  ", description: "desc", opened_at: "2026-11-29T00:00:00Z" },
      { app_id: "safe-app", name: "duplicate" },
      { app_id: "missing-name", name: " " },
    ])),
    [{
      app_id: "safe-app",
      name: "Safe",
      description: "desc",
      opened_at: "2026-11-29T00:00:00Z",
    }],
  );
});

test("recent applications move a reopened app to the front and enforce the limit", () => {
  const storage = memoryStorage();
  for (let index = 0; index < RECENT_APPLICATIONS_LIMIT + 2; index++) {
    rememberRecentApplication(
      { app_id: `app-${index}`, name: `应用 ${index}`, description: "业务说明" },
      storage,
      `2026-11-29T00:00:0${index}Z`,
    );
  }
  const reopened = rememberRecentApplication(
    { app_id: "app-3", name: "应用 3", description: "已更新" },
    storage,
    "2026-11-29T01:00:00Z",
  );
  assert.equal(reopened.length, RECENT_APPLICATIONS_LIMIT);
  assert.equal(reopened[0].app_id, "app-3");
  assert.equal(reopened[0].description, "已更新");
  assert.equal(reopened.filter(row => row.app_id === "app-3").length, 1);
  assert.deepEqual(readRecentApplications(storage), reopened);
});

test("recent applications are removed without treating local state as authorization", () => {
  const storage = memoryStorage({
    [RECENT_APPLICATIONS_KEY]: JSON.stringify([
      { app_id: "revoked-app", name: "已撤权应用", description: "", opened_at: "2026-11-29T00:00:00Z" },
      { app_id: "available-app", name: "可用应用", description: "", opened_at: "2026-11-29T00:00:00Z" },
    ]),
  });
  const rows = forgetRecentApplication("revoked-app", storage);
  assert.deepEqual(rows.map(row => row.app_id), ["available-app"]);
  assert.deepEqual(readRecentApplications(storage).map(row => row.app_id), ["available-app"]);
});

test("recent application storage failures never block app entry", () => {
  const unavailable: RecentApplicationStorage = {
    getItem: () => {
      throw new Error("blocked");
    },
    setItem: () => {
      throw new Error("blocked");
    },
  };
  assert.deepEqual(readRecentApplications(unavailable), []);
  const rows = rememberRecentApplication(
    { app_id: "safe-app", name: "安全应用", description: "" },
    unavailable,
    "2026-11-29T00:00:00Z",
  );
  assert.deepEqual(rows.map(row => row.app_id), ["safe-app"]);
  assert.deepEqual(readRecentApplications(unavailable), []);
});
