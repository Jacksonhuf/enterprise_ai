const KEY = "cognara_list_memory";

export interface ListMemory {
  path: string;
  scroll: number;
  focus: string;
}

export function rememberList(path: string, scroll: number, focus = "") {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ path, scroll, focus } satisfies ListMemory));
  } catch {
    // Ignore storage failures; return still uses the route query.
  }
}

export function readListMemory(path: string): ListMemory | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return null;
    const data = JSON.parse(raw) as ListMemory;
    return data.path === path ? data : null;
  } catch {
    return null;
  }
}
