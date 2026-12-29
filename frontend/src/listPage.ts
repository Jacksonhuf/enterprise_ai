export function pageSlice<T>(items: T[], page: number, pageSize: number) {
  const start = Math.max(0, (page - 1) * pageSize);
  return items.slice(start, start + pageSize);
}

export function pageCount(total: number, pageSize: number) {
  return Math.max(1, Math.ceil(total / Math.max(1, pageSize)));
}

export function updatedWithin(value: string, days: string) {
  if (!days) return true;
  if (!value) return false;
  const stamp = Date.parse(value);
  if (Number.isNaN(stamp)) return false;
  const windowMs = Number(days) * 24 * 60 * 60 * 1000;
  return Date.now() - stamp <= windowMs;
}
