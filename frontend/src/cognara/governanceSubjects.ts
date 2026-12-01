export interface DirectorySubjectRow {
  id: string;
  name: string;
  status?: string;
}

export interface SubjectOption {
  label: string;
  value: string;
}

function isSubjectActive(status: unknown): boolean {
  if (typeof status !== "string") return true;
  const normalized = status.trim().toUpperCase();
  if (!normalized) return true;
  return !["DISABLED", "INACTIVE", "SUSPENDED", "停用", "禁用"].includes(normalized);
}

export function normalizeDirectorySubjects(raw: unknown): DirectorySubjectRow[] {
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  const rows: DirectorySubjectRow[] = [];
  for (const item of raw) {
    if (!item || typeof item !== "object") continue;
    const record = item as Record<string, unknown>;
    const id = typeof record.id === "string" ? record.id.trim() : "";
    if (!id || seen.has(id)) continue;
    seen.add(id);
    const name =
      typeof record.name === "string" && record.name.trim()
        ? record.name.trim()
        : id;
    const status = typeof record.status === "string" ? record.status.trim() : "";
    rows.push({ id, name, status });
  }
  return rows;
}

export function buildGrantSubjectOptions(
  subjectType: string,
  apps: Array<{ app_id: string; draft: { basic: { name: string } } }>,
  users: DirectorySubjectRow[],
  groups: DirectorySubjectRow[],
): SubjectOption[] {
  if (subjectType === "APPLICATION") {
    return apps.map((a) => ({ label: a.draft.basic.name || a.app_id, value: a.app_id }));
  }
  if (subjectType === "USER") {
    return users
      .filter((u) => isSubjectActive(u.status))
      .map((u) => ({ label: u.name === u.id ? u.id : `${u.name} (${u.id})`, value: u.id }));
  }
  if (subjectType === "GROUP") {
    return groups
      .filter((g) => isSubjectActive(g.status))
      .map((g) => ({ label: g.name === g.id ? g.id : `${g.name} (${g.id})`, value: g.id }));
  }
  return [];
}

export function resolveDirectorySubjectLabel(
  id: string,
  users: DirectorySubjectRow[],
  groups: DirectorySubjectRow[],
): string | undefined {
  const user = users.find((u) => u.id === id);
  if (user) return user.name;
  const group = groups.find((g) => g.id === id);
  if (group) return group.name;
  return undefined;
}
