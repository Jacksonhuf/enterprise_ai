import { sessionFetch } from "./auth";

export const AUTH_TOKEN_KEY = "cognara_auth_token";
export const DEMO_IDENTITY_KEY = "cognara_demo_identity";

export interface FieldIssue {
  path: string;
  code: string;
  message?: string;
}

export class APIError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId?: string,
    public issues: FieldIssue[] = [],
  ) {
    super(message);
  }
}

function read(key: string) {
  try {
    return sessionStorage.getItem(key) || localStorage.getItem(key) || "";
  } catch {
    return "";
  }
}

export function credential() {
  return read(AUTH_TOKEN_KEY) || read(DEMO_IDENTITY_KEY);
}

export function setDemoIdentity(id: string) {
  sessionStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.setItem(DEMO_IDENTITY_KEY, id);
}

export function setAuthToken(token: string) {
  localStorage.removeItem(DEMO_IDENTITY_KEY);
  sessionStorage.setItem(AUTH_TOKEN_KEY, token);
}

export function clearCredentials() {
  sessionStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(DEMO_IDENTITY_KEY);
}

export interface AuthModeInfo {
  auth_mode: "shared_sso" | "demo" | "unconfigured";
  demo_identities_enabled: boolean;
  provider_name: string;
  sso_login_url: string;
  host_login_enabled?: boolean;
}

export interface Principal {
  tenant_id: string;
  actor_user_id: string;
  name: string;
  role: RoleName;
  scope: string;
}

type RoleName = "user" | "engineer" | "admin";

async function parse(response: Response) {
  const text = await response.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }
  if (!response.ok) {
    throw new APIError(
      response.status,
      data?.error?.code || "REQUEST_FAILED",
      data?.error?.message || "请求未完成",
      typeof data?.request_id === "string" ? data.request_id : undefined,
      Array.isArray(data?.error?.issues) ? data.error.issues : [],
    );
  }
  return data;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  const token = credential();
  if (token) headers.set("Authorization", "Bearer " + token);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const response = await sessionFetch(path, { ...init, headers, credentials: "same-origin" }, !token);
  return parse(response) as Promise<T>;
}

export async function fetchAuthMode(): Promise<AuthModeInfo> {
  const response = await fetch("/api/v1/cognitive/auth-mode", { headers: { Accept: "application/json" } });
  const data = await parse(response);
  const mode = data.auth_mode === "shared_sso" || data.auth_mode === "demo" ? data.auth_mode : "unconfigured";
  return {
    auth_mode: mode,
    demo_identities_enabled: mode === "demo" && data.demo_identities_enabled === true,
    provider_name: typeof data.provider_name === "string" ? data.provider_name : "",
    sso_login_url: typeof data.sso_login_url === "string" ? data.sso_login_url : "",
    host_login_enabled: data.host_login_enabled === true,
  };
}

export function formatError(error: unknown) {
  if (error instanceof APIError) {
    const message = error.status === 409 && (!error.message || error.message === "请求未完成")
      ? "当前数据已被更新，请刷新后重试。"
      : error.message;
    return error.requestId ? `${message}（请求编号：${error.requestId}）` : message;
  }
  return error instanceof Error ? error.message : "操作未完成";
}

export function accessNotice(error: unknown, deniedText: string) {
  if (error instanceof APIError && error.status === 401) return "当前账户未登录或会话已失效。";
  if (error instanceof APIError && error.status === 403) return deniedText;
  return formatError(error);
}

export function searchNotice(error: unknown, deniedText: string, query: string) {
  const notice = accessNotice(error, deniedText);
  if (error instanceof APIError && (error.status === 401 || error.status === 403)) return notice;
  if (query.trim()) return notice ? "搜索失败，请重试。" + notice : "搜索失败，请重试。";
  return notice;
}

export async function workbench<T>(path: string, body: unknown, key?: string): Promise<T> {
  const headers: Record<string, string> = { "X-Request-ID": crypto.randomUUID() };
  if (key) headers["Idempotency-Key"] = key;
  return api<T>("/api/v1/cognitive/workbench/v1" + path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
}
