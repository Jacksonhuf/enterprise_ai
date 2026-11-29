export function routeViewKey(
  path: string,
  query: Record<string, unknown>,
): string {
  const params = new URLSearchParams();
  for (const key of Object.keys(query)
    .filter(key => key !== "tab" && !(path === "/apps" && key === "view"))
    .sort()) {
    const raw = query[key];
    const values = Array.isArray(raw) ? raw : [raw];
    for (const value of values) {
      if (value !== null && value !== undefined) params.append(key, String(value));
    }
  }
  const suffix = params.toString();
  return suffix ? `${path}?${suffix}` : path;
}
