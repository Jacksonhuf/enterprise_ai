import type { AuthModeInfo } from "./types";
import type { EvidenceGraphResponseShape } from "./evidenceGraphPresentation";

export const AUTH_TOKEN_KEY = "cognara_auth_token";
const HOST_REFRESH_KEY = "cognara_host_refresh_token";
let credentialEpoch = 0;
export const credentialVersion = () => credentialEpoch;
export const DEMO_IDENTITY_KEY = "cognara_demo_identity";

export class APIError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId?: string,
  ) {
    super(message);
  }
}

function readStorage(kind: "session" | "local", key: string): string {
  try {
    const store =
      kind === "session"
        ? typeof sessionStorage === "undefined"
          ? null
          : sessionStorage
        : typeof localStorage === "undefined"
          ? null
          : localStorage;
    return store?.getItem(key) || "";
  } catch {
    return "";
  }
}

function writeStorage(kind: "session" | "local", key: string, value: string | null) {
  try {
    const store =
      kind === "session"
        ? typeof sessionStorage === "undefined"
          ? null
          : sessionStorage
        : typeof localStorage === "undefined"
          ? null
          : localStorage;
    if (!store) return;
    if (value === null) {
      store.removeItem(key);
    } else {
      store.setItem(key, value);
    }
  } catch {
    // Storage can be unavailable in restricted browser contexts.
  }
}

export const credential = () =>
  readStorage("session", AUTH_TOKEN_KEY) ||
  readStorage("local", DEMO_IDENTITY_KEY) ||
  "";

export function setAuthToken(token: string, refreshToken = "") {
  credentialEpoch++;
  writeStorage("session", HOST_REFRESH_KEY, refreshToken || null);
  const cleaned = token.trim();
  writeStorage("local", DEMO_IDENTITY_KEY, null);
  writeStorage("session", AUTH_TOKEN_KEY, cleaned || null);
}

export function setDemoIdentity(id: string) {
  credentialEpoch++;
  writeStorage("session", HOST_REFRESH_KEY, null);
  writeStorage("session", AUTH_TOKEN_KEY, null);
  writeStorage("local", DEMO_IDENTITY_KEY, id);
}

export function clearDemoIdentity() {
  credentialEpoch++;
  writeStorage("local", DEMO_IDENTITY_KEY, null);
}

export function clearCredentials() {
  credentialEpoch++;
  writeStorage("session", HOST_REFRESH_KEY, null);
  writeStorage("session", AUTH_TOKEN_KEY, null);
  writeStorage("local", DEMO_IDENTITY_KEY, null);
}

export async function fetchAuthMode(): Promise<AuthModeInfo> {
  const response = await fetch(prefix + "/auth-mode", {
    headers: { Accept: "application/json" },
  });
  const data = await response.json();
  if (!response.ok) {
    throw new APIError(
      response.status,
      data.error?.code || "REQUEST_FAILED",
      data.error?.message || "无法获取登录模式",
      safeRequestID(data.request_id),
    );
  }
  const mode =
    data.auth_mode === "shared_sso" || data.auth_mode === "demo"
      ? data.auth_mode
      : "unconfigured";
  const safeUrl =
    typeof data.sso_login_url === "string" &&
    (/^https?:\/\//i.test(data.sso_login_url.trim()) ||
      (data.sso_login_url.trim().startsWith("/") &&
        !data.sso_login_url.trim().startsWith("//") &&
        !data.sso_login_url.trim().includes("\\")))
      ? data.sso_login_url.trim()
      : "";
  return {
    auth_mode: mode,
    ...(data.host_login_enabled === true && mode === "shared_sso" ? { host_login_enabled: true } : {}),
    demo_identities_enabled:
      mode === "demo" && data.demo_identities_enabled === true,
    provider_name:
      typeof data.provider_name === "string" ? data.provider_name.trim() : "",
    sso_login_url: safeUrl,
  };
}

export async function logoutRemote(token: string, hostSession = false): Promise<void> {
  const authKitLogout = fetch("/api/v1/authkit/logout", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: "{}",
    signal: AbortSignal.timeout(5000),
  }).catch(() => null);
  if (!token.trim()) {
    await authKitLogout;
    return;
  }
  try {
    const response = await fetch(prefix + "/logout", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: "{}",
      signal: AbortSignal.timeout(5000),
    });
    if (hostSession && response.status === 401) {
      await hostAuthRequest("logout", {}, token);
    }
  } catch {
    // Best-effort remote revocation; local credentials are already cleared.
  }
  await authKitLogout;
}
type HostSession = { token: string; refresh_token: string };
export const hasHostSession = () => Boolean(readStorage("session", HOST_REFRESH_KEY));

type HostAuthFailureBody = {
  error?: {
    code?: number | string;
    message?: string;
  } | string;
  message?: string;
  request_id?: string;
};

function hostAuthFailure(status: number, data: HostAuthFailureBody | null): APIError {
  const nested = data?.error;
  const serverCode = typeof nested === "object" ? String(nested?.code ?? "") : "";
  const message = typeof nested === "string" ? nested : nested?.message;
  const serverMessage = typeof message === "string" && message ? message : data?.message;
  const normalized = typeof serverMessage === "string" ? serverMessage.trim().toLowerCase() : "";
  const requestId = safeRequestID(data?.request_id);
  if (
    serverCode === "2500" ||
    normalized.includes("user with this email already exists")
  ) {
    return new APIError(
      status,
      "ACCOUNT_EMAIL_EXISTS",
      "该邮箱已注册。请返回登录；如忘记密码，请联系管理员重置。",
      requestId,
    );
  }
  if (
    serverCode === "2501" ||
    normalized.includes("user with this username already exists")
  ) {
    return new APIError(
      status,
      "ACCOUNT_USERNAME_EXISTS",
      "该姓名已被使用，请换一个姓名。",
      requestId,
    );
  }
  if (normalized.includes("public registration is disabled")) {
    return new APIError(
      status,
      "REGISTRATION_DISABLED",
      "当前环境未开放个人注册，请联系管理员或使用邀请注册。",
      requestId,
    );
  }
  if (status === 401) {
    return new APIError(status, "INVALID_CREDENTIALS", "邮箱或密码不正确。", requestId);
  }
  if (status === 429) {
    return new APIError(status, "RATE_LIMITED", "请求过于频繁，请稍后重试。", requestId);
  }
  if (status >= 500) {
    return new APIError(
      status,
      "HOST_AUTH_UNAVAILABLE",
      "账号服务暂时不可用，请稍后重试。",
      requestId,
    );
  }
  if (status === 400 || status === 403) {
    return new APIError(
      status,
      "HOST_AUTH_REJECTED",
      "账号信息未通过校验，请检查姓名、邮箱和密码。",
      requestId,
    );
  }
  return new APIError(
    status,
    "HOST_AUTH_FAILED",
    "账号请求未完成，请稍后重试或联系管理员。",
    requestId,
  );
}

export function hostAuthRecoveryAction(error: unknown): "login" | "" {
  return error instanceof APIError && error.code === "ACCOUNT_EMAIL_EXISTS" ? "login" : "";
}

export async function hostAuthRequest<T>(operation: string, body?: unknown, accessToken = ""): Promise<T> {
  const response = await fetch("/api/v1/auth/" + operation, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", ...(accessToken ? { Authorization: "Bearer " + accessToken } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  });
  let data: HostAuthFailureBody | null = null;
  try {
    data = await response.json();
  } catch {
    if (response.ok) throw new APIError(response.status, "INVALID_RESPONSE", "账号服务返回了无效响应。");
  }
  if (!response.ok) throw hostAuthFailure(response.status, data);
  return data as T;
}

let refreshing: { epoch: number; promise: Promise<boolean> } | undefined;
let refreshingCookie: Promise<boolean> | undefined;
async function refreshHostSession(epoch: number, access: string): Promise<boolean> {
  if (epoch !== credentialEpoch) return false;
  if (access !== credential()) return true;
  const refresh = readStorage("session", HOST_REFRESH_KEY);
  if (!access || !refresh) return false;
  if (refreshing?.epoch === epoch) return refreshing.promise;
  const promise = (async () => {
    try {
      const data = await hostAuthRequest<{access_token: string; refresh_token: string}>("refresh", { refreshToken: refresh });
      if (epoch !== credentialEpoch || !data.access_token || !data.refresh_token) return false;
      writeStorage("session", AUTH_TOKEN_KEY, data.access_token);
      writeStorage("session", HOST_REFRESH_KEY, data.refresh_token);
      return true;
    } catch {
      return false;
    }
  })();
  refreshing = { epoch, promise };
  try { return await promise; }
  finally { if (refreshing?.promise === promise) refreshing = undefined; }
}

async function refreshCookieSession(): Promise<boolean> {
  if (refreshingCookie) return refreshingCookie;
  refreshingCookie = (async () => {
    try {
      const response = await fetch("/api/v1/authkit/refresh", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: "{}",
        signal: AbortSignal.timeout(5000),
      });
      return response.ok;
    } catch {
      return false;
    }
  })();
  try {
    return await refreshingCookie;
  } finally {
    refreshingCookie = undefined;
  }
}

export async function switchHostTenant(tenantID: number) {
  const epoch = credentialEpoch;
  const access = credential();
  if (!access || !hasHostSession()) throw new Error("请重新登录");
  if (refreshing?.epoch === epoch) await refreshing.promise;
  if (epoch !== credentialEpoch) throw new Error("账户已变化，请重试");
  const session = await hostAuthRequest<HostSession>("switch-tenant", {
    tenant_id: tenantID, refresh_token: readStorage("session", HOST_REFRESH_KEY),
  }, credential());
  if (epoch !== credentialEpoch || !session.token || !session.refresh_token) throw new Error("切换工作区未完成");
  setAuthToken(session.token, session.refresh_token);
}

async function requestWithSession(path: string, init: RequestInit = {}): Promise<Response> {
  const access = credential(), epoch = credentialEpoch;
  const send = (token: string) => fetch(path, {
    ...init,
    headers: {
      ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  let response = await send(access);
  if (response.status === 401 && path.startsWith("/api/v1/") && !init.headers && !init.signal?.aborted) {
    if (access && await refreshHostSession(epoch, access) && epoch === credentialEpoch) {
      response = await send(credential());
    } else if (!access && await refreshCookieSession()) {
      response = await send("");
    }
  }
  return response;
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await requestWithSession(path, init);
  const data = await response.json();
  if (!response.ok)
    throw new APIError(
      response.status,
      data.error?.code || "REQUEST_FAILED",
      data.error?.message || "请求未完成",
      safeRequestID(data.request_id),
    );
  return data;
}
export const post = <T = any>(path: string, data: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) });
export const put = <T = any>(path: string, data: unknown) =>
  api<T>(path, { method: "PUT", body: JSON.stringify(data) });
export const prefix = "/api/v1/cognitive";
export function getEvidenceGraph(
  executionId: string,
  sessionId: string,
  messageId: string,
  signal?: AbortSignal,
) {
  const query = new URLSearchParams({
    session_id: sessionId,
    message_id: messageId,
  });
  return api<EvidenceGraphResponseShape>(
    `${prefix}/evidence/${encodeURIComponent(executionId)}/graph?${query}`,
    { signal },
  );
}
// SSE parser handles split CRLF/frame boundaries and consumes only the existing message stream.
export async function sendTurn(
  sessionId: string,
  query: string,
  onEvent: (type: string, data: any) => void,
  signal?: AbortSignal,
) {
  const response = await requestWithSession(
    `/api/v1/agent-chat/${encodeURIComponent(sessionId)}`,
    { method: "POST", body: JSON.stringify({ query }), signal },
  );
  if (!response.ok) {
    const e = await response.json();
    throw new APIError(
      response.status,
      e.error?.code,
      e.error?.message || "运行失败",
      safeRequestID(e.request_id),
    );
  }
  if (!response.body) throw new Error("响应没有消息流");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      if (buffer.length > 2 * 1024 * 1024)
        throw new Error("消息流超过大小限制");
      buffer = buffer.replace(/\r\n/g, "\n");
      let split: number;
      while ((split = buffer.indexOf("\n\n")) >= 0) {
        const frame = buffer.slice(0, split);
        buffer = buffer.slice(split + 2);
        let type = "message";
        const lines: string[] = [];
        for (const line of frame.split("\n")) {
          if (line.startsWith("event:")) type = line.slice(6).trim();
          if (line.startsWith("data:")) lines.push(line.slice(5).trimStart());
        }
        if (lines.length) onEvent(type, JSON.parse(lines.join("\n")));
      }
      if (done) break;
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

function safeRequestID(value: unknown) {
  return typeof value === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(value)
    ? value
    : undefined;
}
export function formatAPIError(error: unknown) {
  if (error instanceof APIError && error.requestId)
    return `${error.message}（请求编号：${error.requestId}）`;
  return error instanceof Error ? error.message : "操作未完成";
}
export function isFailClosedStatus(error: unknown): boolean {
  return error instanceof APIError && [401, 403, 404].includes(error.status);
}
