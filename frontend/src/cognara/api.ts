import type { AuthModeInfo } from "./types";

export const AUTH_TOKEN_KEY = "cognara_auth_token";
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

export function setAuthToken(token: string) {
  const cleaned = token.trim();
  writeStorage("local", DEMO_IDENTITY_KEY, null);
  writeStorage("session", AUTH_TOKEN_KEY, cleaned || null);
}

export function setDemoIdentity(id: string) {
  writeStorage("session", AUTH_TOKEN_KEY, null);
  writeStorage("local", DEMO_IDENTITY_KEY, id);
}

export function clearCredentials() {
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
    /^https?:\/\//i.test(data.sso_login_url.trim())
      ? data.sso_login_url.trim()
      : "";
  return {
    auth_mode: mode,
    demo_identities_enabled:
      mode === "demo" && data.demo_identities_enabled === true,
    provider_name:
      typeof data.provider_name === "string" ? data.provider_name.trim() : "",
    sso_login_url: safeUrl,
  };
}

export async function logoutRemote(token: string): Promise<void> {
  if (!token.trim()) return;
  try {
    await fetch(prefix + "/logout", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: "{}",
      signal: AbortSignal.timeout(5000),
    });
  } catch {
    // Best-effort remote revocation; local credentials are already cleared.
  }
}
export async function api<T = any>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${credential()}`,
      ...init.headers,
    },
  });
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
// SSE parser handles split CRLF/frame boundaries and consumes only the existing message stream.
export async function sendTurn(
  sessionId: string,
  query: string,
  onEvent: (type: string, data: any) => void,
  signal?: AbortSignal,
) {
  const response = await fetch(
    `/api/v1/agent-chat/${encodeURIComponent(sessionId)}`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${credential()}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ query }),
      signal,
    },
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
