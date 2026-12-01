export const RECENT_APPLICATIONS_KEY = "cognara_recent_applications_v1";
export const RECENT_APPLICATIONS_LIMIT = 6;

export interface RecentApplication {
  app_id: string;
  name: string;
  description: string;
  opened_at: string;
}

export interface RecentApplicationStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem?(key: string): void;
}

function browserStorage(): RecentApplicationStorage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

function cleanText(value: unknown, limit: number) {
  return typeof value === "string"
    ? value.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").trim().slice(0, limit)
    : "";
}

function cleanID(value: unknown) {
  const id = cleanText(value, 128);
  return /^[A-Za-z0-9][A-Za-z0-9._:-]*$/.test(id) ? id : "";
}

function cleanTime(value: unknown) {
  const time = cleanText(value, 64);
  return Number.isFinite(Date.parse(time)) ? time : "";
}

export function parseRecentApplications(raw: string | null): RecentApplication[] {
  if (!raw) return [];
  let values: unknown;
  try {
    values = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(values)) return [];

  const seen = new Set<string>();
  const result: RecentApplication[] = [];
  for (const value of values) {
    if (!value || typeof value !== "object") continue;
    const row = value as Record<string, unknown>;
    const appID = cleanID(row.app_id);
    const name = cleanText(row.name, 80);
    if (!appID || !name || seen.has(appID)) continue;
    seen.add(appID);
    result.push({
      app_id: appID,
      name,
      description: cleanText(row.description, 300),
      opened_at: cleanTime(row.opened_at),
    });
    if (result.length >= RECENT_APPLICATIONS_LIMIT) break;
  }
  return result;
}

export function readRecentApplications(
  storage: RecentApplicationStorage | null = browserStorage(),
): RecentApplication[] {
  if (!storage) return [];
  try {
    return parseRecentApplications(storage.getItem(RECENT_APPLICATIONS_KEY));
  } catch {
    return [];
  }
}

function writeRecentApplications(
  rows: RecentApplication[],
  storage: RecentApplicationStorage | null,
) {
  if (!storage) return rows;
  try {
    storage.setItem(RECENT_APPLICATIONS_KEY, JSON.stringify(rows));
  } catch {
    // Storage can be unavailable in restricted browser contexts.
  }
  return rows;
}

export function rememberRecentApplication(
  app: Pick<RecentApplication, "app_id" | "name" | "description">,
  storage: RecentApplicationStorage | null = browserStorage(),
  openedAt = new Date().toISOString(),
): RecentApplication[] {
  const appID = cleanID(app.app_id);
  const name = cleanText(app.name, 80);
  if (!appID || !name) return readRecentApplications(storage);
  const entry: RecentApplication = {
    app_id: appID,
    name,
    description: cleanText(app.description, 300),
    opened_at: cleanTime(openedAt) || new Date().toISOString(),
  };
  const rows = [
    entry,
    ...readRecentApplications(storage).filter(row => row.app_id !== appID),
  ].slice(0, RECENT_APPLICATIONS_LIMIT);
  return writeRecentApplications(rows, storage);
}

export function forgetRecentApplication(
  appID: string,
  storage: RecentApplicationStorage | null = browserStorage(),
): RecentApplication[] {
  const id = cleanID(appID);
  const rows = id
    ? readRecentApplications(storage).filter(row => row.app_id !== id)
    : readRecentApplications(storage);
  return writeRecentApplications(rows, storage);
}

export function clearRecentApplications(
  storage: RecentApplicationStorage | null = browserStorage(),
): void {
  if (!storage) return;
  try {
    if (typeof storage.removeItem === "function") {
      storage.removeItem(RECENT_APPLICATIONS_KEY);
      return;
    }
    storage.setItem(RECENT_APPLICATIONS_KEY, "[]");
  } catch {
    // Storage can be unavailable in restricted browser contexts.
  }
}
