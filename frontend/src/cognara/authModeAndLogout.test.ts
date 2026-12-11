import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { createPinia, setActivePinia } from "pinia";
import { AUTH_TOKEN_KEY, DEMO_IDENTITY_KEY, api, credential, setAuthToken } from "./api";
import {
  RECENT_APPLICATIONS_KEY,
  readRecentApplications,
  rememberRecentApplication,
} from "./recentApplications";
import { useCognaraAuth } from "./stores/auth";

function createMemoryStorage() {
  const map = new Map<string, string>();
  return {
    getItem(key: string) {
      return map.has(key) ? map.get(key)! : null;
    },
    setItem(key: string, value: string) {
      map.set(key, value);
    },
    removeItem(key: string) {
      map.delete(key);
    },
  };
}

function setupStores() {
  setActivePinia(createPinia());
  const local = createMemoryStorage();
  const session = createMemoryStorage();
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: local,
  });
  Object.defineProperty(globalThis, "sessionStorage", {
    configurable: true,
    value: session,
  });
  return { auth: useCognaraAuth(), local, session };
}

const jsonResp = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });

test("loadAuthMode reflects shared_sso, demo, and fail-closed unconfigured modes", async (t) => {
  const { auth, local } = setupStores();
  local.setItem(DEMO_IDENTITY_KEY, "demo-user");

  t.mock.method(globalThis, "fetch", async () =>
    jsonResp({
      auth_mode: "shared_sso",
      demo_identities_enabled: true, // client must ignore true when mode is shared_sso
      provider_name: "企业 OIDC",
      sso_login_url: "javascript:alert(1)",
    }),
  );
  const sso = await auth.loadAuthMode();
  assert.equal(sso.auth_mode, "shared_sso");
  assert.equal(sso.demo_identities_enabled, false);
  assert.equal(sso.provider_name, "企业 OIDC");
  assert.equal(sso.sso_login_url, "");
  assert.equal(auth.authMode, "shared_sso");
  assert.equal(auth.demoIdentitiesEnabled, false);
  assert.equal(local.getItem(DEMO_IDENTITY_KEY), null);

  t.mock.method(globalThis, "fetch", async () =>
    jsonResp({ error: { message: "服务不可用" } }, 503),
  );
  await assert.rejects(() => auth.loadAuthMode());
  assert.equal(auth.authMode, "unconfigured");
  assert.equal(auth.demoIdentitiesEnabled, false);
  assert.ok(auth.authModeError);
});

test("AuthKit may expose a same-origin relative SSO start URL", async (t) => {
  const { auth } = setupStores();
  t.mock.method(globalThis, "fetch", async () =>
    jsonResp({
      auth_mode: "shared_sso",
      provider_name: "独立 OIDC",
      sso_login_url: "/api/v1/authkit/oidc/start",
    }),
  );
  const info = await auth.loadAuthMode();
  assert.equal(info.sso_login_url, "/api/v1/authkit/oidc/start");
  assert.equal(auth.ssoLoginUrl, "/api/v1/authkit/oidc/start");
});

test("loginWithToken stores bearer JWT in sessionStorage only and clears stale demo identity", async (t) => {
  const { auth, local, session } = setupStores();
  local.setItem(DEMO_IDENTITY_KEY, "demo-admin");

  const seenAuthHeaders: string[] = [];
  t.mock.method(globalThis, "fetch", async (path: any, init?: RequestInit) => {
    const authHeader = (init?.headers as Record<string, string>)?.Authorization || "";
    seenAuthHeaders.push(authHeader);
    if (String(path).endsWith("/me")) {
      return jsonResp({
        tenant_id: "42",
        actor_user_id: "corp-alice",
        name: "陈晓",
        role: "user",
        scope: "east",
        groups: ["supply-east"],
      });
    }
    if (String(path).endsWith("/runtime-status")) {
      return jsonResp({ models_configured: true, mode: "production" });
    }
    return jsonResp({ revision: "r1", values: { density: "comfortable", language: "zh-CN", timezone: "" } });
  });

  await auth.loginWithToken("eyJhbGciOiJSUzI1NiJ9.payload.sig");
  assert.equal(local.getItem(DEMO_IDENTITY_KEY), null);
  assert.equal(session.getItem(AUTH_TOKEN_KEY), "eyJhbGciOiJSUzI1NiJ9.payload.sig");
  assert.equal(credential(), "eyJhbGciOiJSUzI1NiJ9.payload.sig");
  assert.equal(auth.user?.actor_user_id, "corp-alice");
  assert.deepEqual(auth.user?.groups, ["supply-east"]);
  assert.ok(seenAuthHeaders.every((h) => h === "Bearer eyJhbGciOiJSUzI1NiJ9.payload.sig"));
});

test("signOut revokes token remotely and wipes session token, demo identity, recent apps, and store state", async (t) => {
  const { auth, local, session } = setupStores();
  session.setItem(AUTH_TOKEN_KEY, "jwt-active-token");
  local.setItem(DEMO_IDENTITY_KEY, "demo-user");
  rememberRecentApplication(
    { app_id: "channel-replenishment", name: "渠道补货助手", description: "补货分析" },
    local,
  );
  assert.equal(readRecentApplications(local).length, 1);

  auth.user = {
    tenant_id: "42",
    actor_user_id: "corp-alice",
    name: "陈晓",
    role: "user",
    scope: "east",
    groups: ["supply-east"],
  };
  auth.modelsConfigured = true;

  let logoutCalled = false;
  let authKitLogoutCalled = false;
  let logoutAuthHeader = "";
  let logoutMethod = "";
  t.mock.method(globalThis, "fetch", async (path: any, init?: RequestInit) => {
    if (String(path) === "/api/v1/cognitive/logout") {
      logoutCalled = true;
      logoutMethod = init?.method || "";
      logoutAuthHeader = (init?.headers as Record<string, string>)?.Authorization || "";
      // Credentials must already be cleared before remote logout completes
      assert.equal(credential(), "");
      assert.equal(auth.user, null);
      return jsonResp({ logged_out: true, revoked: true });
    }
    if (String(path) === "/api/v1/authkit/logout") {
      authKitLogoutCalled = true;
      return jsonResp({ logged_out: true });
    }
    return jsonResp({});
  });

  await auth.signOut();
  assert.equal(logoutCalled, true);
  assert.equal(authKitLogoutCalled, true);
  assert.equal(logoutMethod, "POST");
  assert.equal(logoutAuthHeader, "Bearer jwt-active-token");
  assert.equal(session.getItem(AUTH_TOKEN_KEY), null);
  assert.equal(local.getItem(DEMO_IDENTITY_KEY), null);
  assert.equal(local.getItem(RECENT_APPLICATIONS_KEY), null);
  assert.equal(auth.user, null);
  assert.equal(auth.modelsConfigured, false);
});

test("signOut clears an HttpOnly AuthKit cookie session even without a bearer token", async (t) => {
  const { auth } = setupStores();
  auth.user = {
    tenant_id: "42",
    actor_user_id: "oidc-user",
    name: "OIDC User",
    role: "user",
    scope: "east",
  };
  let logoutInit: RequestInit | undefined;
  t.mock.method(globalThis, "fetch", async (path: any, init?: RequestInit) => {
    if (String(path) === "/api/v1/authkit/logout") {
      logoutInit = init;
      return jsonResp({ logged_out: true });
    }
    return jsonResp({});
  });
  await auth.signOut();
  assert.equal(logoutInit?.method, "POST");
  assert.equal(logoutInit?.credentials, "same-origin");
  assert.equal(new Headers(logoutInit?.headers).get("Authorization"), null);
  assert.equal(auth.user, null);
});

test("UI sources do not treat hardcoded demo lists as real identities", () => {
  const here = dirname(fileURLToPath(import.meta.url));
  const loginSource = readFileSync(join(here, "views", "Login.vue"), "utf8");
  const callbackSource = readFileSync(join(here, "views", "AuthCallback.vue"), "utf8");
  const routerSource = readFileSync(join(here, "router.ts"), "utf8");
  const governanceSource = readFileSync(join(here, "views", "Governance.vue"), "utf8");

  assert.match(loginSource, /auth\.authMode\s*===\s*["']shared_sso["']/);
  assert.match(loginSource, /auth\.authMode\s*===\s*["']demo["']/);
  assert.match(loginSource, /v-else-if="!auth\.ssoLoginUrl"/);
  assert.match(callbackSource, /loadAuthMode/);
  assert.match(routerSource, /\/auth\/oidc\/complete/);
  assert.doesNotMatch(callbackSource, /cognara_demo_identity|demo-user|demo-admin/);
  assert.doesNotMatch(governanceSource, /"demo-user"|"demo-engineer"|"demo-admin"|"all-users"/);
});

test("host requests share one refresh and an abandoned refresh cannot restore a signed-out account", async (t) => {
  const { auth } = setupStores();
  setAuthToken("expired", "rotate-me");
  let refreshCount = 0;
  let finishRefresh: (response: Response) => void = () => {};
  t.mock.method(globalThis, "fetch", async (path: string, init: RequestInit) => {
    if (path.endsWith("/auth/refresh")) {
      refreshCount++;
      return new Promise<Response>(resolve => { finishRefresh = resolve; });
    }
    const token = new Headers(init.headers).get("Authorization");
    return token === "Bearer renewed" ? jsonResp({ ok: true }) : jsonResp({}, 401);
  });

  const first = api("/api/v1/cognitive/me");
  const second = api("/api/v1/cognitive/runtime-status");
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(refreshCount, 1);
  finishRefresh(jsonResp({ access_token: "renewed", refresh_token: "rotated" }));
  assert.deepEqual(await Promise.all([first, second]), [{ ok: true }, { ok: true }]);

  setAuthToken("expired-again", "rotate-again");
  const abandoned = assert.rejects(api("/api/v1/cognitive/me"));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(refreshCount, 2);
  auth.logout();
  finishRefresh(jsonResp({ access_token: "stale", refresh_token: "stale-refresh" }));
  await abandoned;
  assert.equal(credential(), "");
});

test("cookie sessions refresh once and replay the request without exposing a bearer token", async (t) => {
  setupStores();
  let refreshCount = 0;
  let apiCount = 0;
  t.mock.method(globalThis, "fetch", async (path: string, init: RequestInit) => {
    if (path === "/api/v1/authkit/refresh") {
      refreshCount++;
      return jsonResp({ refreshed: true });
    }
    apiCount++;
    const authHeader = new Headers(init.headers).get("Authorization");
    assert.equal(authHeader, null);
    return apiCount === 1 ? jsonResp({}, 401) : jsonResp({ ok: true });
  });
  assert.deepEqual(await api("/api/v1/cognitive/me"), { ok: true });
  assert.equal(refreshCount, 1);
  assert.equal(apiCount, 2);
});
