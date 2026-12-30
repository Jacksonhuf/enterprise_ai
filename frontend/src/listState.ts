export interface ListState {
  q: string;
  group: string;
  kind: string;
  status: string;
  domain: string;
  owner: string;
  period: string;
  page: number;
  pageSize: number;
  cursor: string;
  domainRef: string;
  tag: string;
  view: string;
}

const defaults: ListState = {
  q: "",
  group: "all",
  kind: "",
  status: "",
  domain: "",
  owner: "",
  period: "",
  page: 1,
  pageSize: 20,
  cursor: "",
  domainRef: "",
  tag: "",
  view: "",
};

export function readListState(query: Record<string, unknown>): ListState {
  const pageSize = Number(query.pageSize);
  const page = Number(query.page);
  return {
    q: typeof query.q === "string" ? query.q : "",
    group: typeof query.group === "string" ? query.group : defaults.group,
    kind: typeof query.kind === "string" ? query.kind : "",
    status: typeof query.status === "string" ? query.status : "",
    domain: typeof query.domain === "string" ? query.domain : "",
    owner: typeof query.owner === "string" ? query.owner : "",
    period: query.period === "7" || query.period === "30" ? String(query.period) : "",
    page: Number.isInteger(page) && page > 0 ? page : defaults.page,
    pageSize: [10, 20, 50].includes(pageSize) ? pageSize : defaults.pageSize,
    cursor: typeof query.cursor === "string" ? query.cursor : "",
    domainRef: typeof query.domain_ref === "string" ? query.domain_ref : "",
    tag: typeof query.tag === "string" ? query.tag : "",
    view: typeof query.view === "string" ? query.view : "",
  };
}

export function listQuery(state: ListState) {
  const query: Record<string, string> = {};
  if (state.q) query.q = state.q;
  if (state.group && state.group !== "all") query.group = state.group;
  if (state.kind) query.kind = state.kind;
  if (state.status) query.status = state.status;
  if (state.domain) query.domain = state.domain;
  if (state.owner) query.owner = state.owner;
  if (state.period) query.period = state.period;
  if (state.page > 1) query.page = String(state.page);
  if (state.pageSize !== 20) query.pageSize = String(state.pageSize);
  if (state.cursor) query.cursor = state.cursor;
  if (state.domainRef) query.domain_ref = state.domainRef;
  if (state.tag) query.tag = state.tag;
  if (state.view) query.view = state.view;
  return query;
}

export function listPath(path: string, state: ListState) {
  const query = new URLSearchParams(listQuery(state)).toString();
  return query ? path + "?" + query : path;
}

export function returnTarget(from: unknown, fallback: string) {
  return typeof from === "string" && from.startsWith("/") ? from : fallback;
}
