export const SSO_CALLBACK_PATH = "/auth/oidc/complete";
const NEXT_KEY = "cognara_login_next";

// Only same-origin application paths may be resumed after login.
export function safeNext(value: unknown) {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//") || /[\\\u0000-\u001f]/.test(value)) return "/";
  const path = value.split(/[?#]/)[0].toLowerCase().replace(/\/+$/, "");
  return path === "/login" || path === SSO_CALLBACK_PATH ? "/" : value;
}

export function rememberNext(value: unknown) {
  try {
    sessionStorage.setItem(NEXT_KEY, safeNext(value));
  } catch {
    // Storage may be unavailable; login then lands on the home page.
  }
}

export function takeNext() {
  try {
    const value = sessionStorage.getItem(NEXT_KEY);
    sessionStorage.removeItem(NEXT_KEY);
    return safeNext(value);
  } catch {
    return "/";
  }
}

export function authErrorMessage(code: unknown) {
  if (typeof code !== "string" || !code) return "";
  if (code === "IDENTITY_PROVIDER_UNAVAILABLE") return "身份提供方暂时不可用，请稍后重试。";
  if (code === "IDENTITY_NOT_ALLOWED") return "当前身份未获准登录本系统。";
  return "单点登录未完成，请重新登录。";
}

// Bookmarks from the previous frontend.
export function legacyTarget(path: string) {
  const chat = /^\/apps\/([^/]+)\/chat\/([^/]+)\/?$/.exec(path);
  if (chat) return `/chat/${chat[1]}/${chat[2]}`;
  if (path === "/build/apps" || path.startsWith("/build/apps/")) return "/dev/apps";
  if (path === "/services") return "/dev/services";
  if (path.startsWith("/settings/")) return "/settings";
  return "/";
}

function post(path: string, token = "") {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  return fetch(path, { method: "POST", headers, credentials: "same-origin", body: "{}", signal: AbortSignal.timeout(10000) });
}

const RENEWED_KEY = "cognara_session_renewed";

function renewedAt() {
  try {
    return localStorage.getItem(RENEWED_KEY) || "";
  } catch {
    return "";
  }
}

async function renew(seen: string): Promise<boolean> {
  const current = await fetch("/api/v1/authkit/session", { credentials: "same-origin", signal: AbortSignal.timeout(10000) });
  // With a live session the 401 came from a downstream service, unless another request just renewed it.
  if (current.ok) return renewedAt() !== seen;
  if (current.status !== 401 || !(await post("/api/v1/authkit/refresh")).ok) return false;
  try {
    localStorage.setItem(RENEWED_KEY, Date.now() + ":" + Math.random());
  } catch {
    // Only the cross-request hint is lost.
  }
  return true;
}

let renewing: Promise<boolean> | undefined;

function renewSession(seen: string) {
  renewing ??= (async () => {
    try {
      // Refresh tokens rotate, so tabs must not renew at the same time.
      return navigator.locks ? await navigator.locks.request("cognara-session-renew", () => renew(seen)) : await renew(seen);
    } catch {
      return false;
    }
  })().finally(() => {
    renewing = undefined;
  });
  return renewing;
}

export async function sessionFetch(path: string, init: RequestInit, cookieSession: boolean) {
  const seen = renewedAt();
  const response = await fetch(path, init);
  if (response.status !== 401 || !cookieSession || !path.startsWith("/api/v1/")) return response;
  return (await renewSession(seen)) ? fetch(path, init) : response;
}

export async function endSession(token: string) {
  if (token) {
    await post("/api/v1/cognitive/logout", token).catch(() => null);
    return;
  }
  const response = await post("/api/v1/cognitive/logout").catch(() => null);
  if (response?.ok) return;
  // Only an expired session falls back; other failures mean revocation did not complete.
  if (response?.status === 401 && (await post("/api/v1/authkit/logout").catch(() => null))?.ok) return;
  throw new Error("退出未完成，请重试。");
}
