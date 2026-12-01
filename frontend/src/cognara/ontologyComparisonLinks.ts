export type ComparisonFilters = {
  action: "" | "ADDED" | "REMOVED" | "CHANGED";
  change_type: "" | "ENTITY" | "RELATION";
  query: string;
};

export function parseComparisonFilters(params: Record<string, unknown>): ComparisonFilters {
  const action = params.action;
  const type = params.changeType;
  const query = typeof params.q === "string" ? params.q.trim() : "";
  return {
    action: action === "ADDED" || action === "REMOVED" || action === "CHANGED" ? action : "",
    change_type: type === "ENTITY" || type === "RELATION" ? type : "",
    query: query.length <= 160 ? query : "",
  };
}

export function comparisonFilterQuery(filters: ComparisonFilters): Record<string, string> {
  const params: Record<string, string> = {};
  if (filters.action) params.action = filters.action;
  if (filters.change_type) params.changeType = filters.change_type;
  if (filters.query) params.q = filters.query;
  return params;
}
