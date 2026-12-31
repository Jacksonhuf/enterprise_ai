import assert from "node:assert/strict";
import test from "node:test";
import { authErrorMessage, endSession, legacyTarget, safeNext, sessionFetch } from "./auth.ts";

const store = new Map<string, string>();
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v) },
});

function serve(handler: (path: string) => number) {
  const calls: string[] = [];
  globalThis.fetch = (async (path: string) => {
    calls.push(path);
    return new Response("{}", { status: handler(path) });
  }) as typeof fetch;
  return calls;
}

test("login resumes only same-origin application paths", () => {
  assert.equal(safeNext("/assets?q=1"), "/assets?q=1");
  for (const bad of [undefined, "https://x.test", "//x.test", "/\\x.test", "/login?next=/", "/auth/oidc/complete"]) {
    assert.equal(safeNext(bad), "/");
  }
});

test("old and unknown paths lead to an existing page", () => {
  assert.equal(legacyTarget("/apps"), "/");
  assert.equal(legacyTarget("/apps/a/chat/s"), "/chat/a/s");
  assert.equal(legacyTarget("/build/apps/a/edit"), "/dev/apps");
  assert.equal(legacyTarget("/settings/profile"), "/settings");
  assert.equal(legacyTarget("/nowhere"), "/");
});

test("callback errors are explained", () => {
  assert.equal(authErrorMessage(undefined), "");
  assert.match(authErrorMessage("IDENTITY_NOT_ALLOWED"), /未获准/);
  assert.match(authErrorMessage("OTHER"), /重新登录/);
});

test("an expired cookie session is renewed once for parallel requests", async () => {
  let live = false;
  const calls = serve((path) => {
    if (path.endsWith("/refresh")) live = true;
    return live ? 200 : 401;
  });
  const results = await Promise.all([sessionFetch("/api/v1/a", {}, true), sessionFetch("/api/v1/b", {}, true)]);
  assert.deepEqual(results.map((r) => r.status), [200, 200]);
  assert.equal(calls.filter((c) => c.endsWith("/refresh")).length, 1);
});

test("downstream 401s and bearer requests are not retried", async () => {
  let calls = serve((path) => (path.endsWith("/session") ? 200 : 401));
  assert.equal((await sessionFetch("/api/v1/a", {}, true)).status, 401);
  assert.deepEqual(calls, ["/api/v1/a", "/api/v1/authkit/session"]);
  calls = serve(() => 401);
  await sessionFetch("/api/v1/a", {}, false);
  assert.deepEqual(calls, ["/api/v1/a"]);
});

test("cookie logout falls back to AuthKit and reports failure", async () => {
  const calls = serve((path) => (path.includes("/authkit/") ? 200 : 401));
  await endSession("");
  assert.deepEqual(calls, ["/api/v1/cognitive/logout", "/api/v1/authkit/logout"]);
  const failed = serve((path) => (path.includes("/authkit/") ? 200 : 503));
  await assert.rejects(endSession(""));
  assert.deepEqual(failed, ["/api/v1/cognitive/logout"]);
  serve(() => 401);
  await assert.rejects(endSession(""));
});
