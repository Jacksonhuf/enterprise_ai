import { api } from "./api";
import { browseGroup, kindByCatalog, kindLabels, lifecycleLabel } from "./nav";

export interface CatalogItem {
  id: string;
  name: string;
  kind: string;
  kindLabel: string;
  domain: string;
  status: string;
  summary: string;
  owner: string;
  updated: string;
  subject: string;
  version: string;
  resourceType: string;
  credentialRef: string;
  acquisition: string;
  aliases: string[];
  domains: string[];
  tags: string[];
  match: string;
}

const matchLabels: Record<string, string> = { ALIAS: "别名", ALIASES: "别名", SYNONYM: "别名", TAG: "标签", DESCRIPTION: "描述", DEFINITION: "定义", ID: "标识", LOCAL_NAME: "标识", NAME: "名称" };

function strings(value: unknown) {
  return Array.isArray(value) ? value.map(String) : [];
}

function matchOf(raw: Record<string, unknown>) {
  if (raw.match_kind === "RELATED") return "关联资产";
  const first = Array.isArray(raw.matches) ? raw.matches[0] : null;
  const field = String(first?.evidence?.[0]?.field || "");
  if (first?.reference?.iri) return "模型内容";
  return matchLabels[field] || (field ? "资产内容" : "");
}

export function mapCatalogItem(raw: Record<string, unknown>): CatalogItem {
  const kindCode = String(raw.kind || raw.asset_type || "");
  const kind = kindByCatalog[kindCode] || "";
  return {
    id: String(raw.asset_id || raw.id || ""),
    name: String(raw.name || "未命名资产"),
    kind,
    kindLabel: kindLabels[kind] || kindCode || "未分类",
    domain: String(raw.domain || raw.professional_domain || (Array.isArray(raw.domains) ? raw.domains[0] : "") || "—"),
    status: lifecycleLabel(String(raw.display_status || raw.status || raw.lifecycle || "")),
    summary: String(raw.summary || ""),
    owner: String(raw.owner_name || raw.owner || raw.responsible || ""),
    updated: String(raw.updated_at || raw.updated || raw.modified_at || ""),
    subject: String(raw.subject_name || raw.subject || raw.related_object || ""),
    version: String(raw.version || raw.model_version || ""),
    resourceType: String(raw.resource_type || raw.source_type || raw.mapping_type || raw.kind_label || ""),
    credentialRef: String(raw.credential_ref || ""),
    acquisition: String(raw.acquisition || raw.acq || raw.metric_source || raw.value_source || ""),
    aliases: Array.isArray(raw.aliases) ? raw.aliases.map(String) : [],
    domains: strings(raw.domains),
    tags: strings(raw.tags),
    match: matchOf(raw),
  };
}

export async function loadCatalog(query: string, cursor: string, limit: number, filters: { domain?: string; tag?: string; kind?: string; view?: string } = {}) {
  const params = new URLSearchParams({ limit: String(Math.min(limit, 20)) });
  if (query) params.set("query", query);
  if (cursor) params.set("cursor", cursor);
  if (filters.domain) params.set("domain_ref", filters.domain);
  if (filters.tag) params.set("tag", filters.tag);
  if (filters.kind) params.set("kind", filters.kind);
  if (filters.view) params.set("view", filters.view);
  const data = await api<{ items?: Record<string, unknown>[]; next_cursor?: string | null; search_mode?: string; truncated?: boolean }>(
    "/api/v1/cognitive/selectors/assets?" + params.toString(),
  );
  return {
    items: (data.items || []).map(mapCatalogItem).filter((item) => item.id),
    next: data.next_cursor || "",
    local: data.search_mode === "LOCAL",
    limited: data.truncated === true,
  };
}

export async function loadAllCatalog(query: string, pageSize = 20, maxPages = 40, filters: { domain?: string; tag?: string; kind?: string; view?: string } = {}) {
  const items: CatalogItem[] = [];
  let cursor = "";
  for (let index = 0; index < maxPages; index += 1) {
    const page = await loadCatalog(query, cursor, pageSize, filters);
    items.push(...page.items);
    if (!page.next) return { items, truncated: false, local: page.local };
    if (page.limited) return { items, truncated: true, local: page.local };
    cursor = page.next;
  }
  return { items, truncated: true, local: false };
}

export const catalogToken = /^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/;

// A4 returns no facet list, so choices come from loaded rows plus the active value.
export function facetChoices(known: string[], seen: string[][], active: string) {
  return [...new Set([...known, ...seen.flat(), active].filter((v) => catalogToken.test(v)))].sort();
}

export const catalogTruncatedNotice = "目录结果超过本次可加载页数，列表未完整显示。请缩小检索条件后重试。";

export function relatedCatalogName(items: CatalogItem[], value: string) {
  if (!value) return "";
  return items.find((item) => item.id === value)?.name || value;
}

export function filterCatalog(items: CatalogItem[], group: string, kind: string, status: string) {
  return items.filter((item) => {
    if (group !== "all" && browseGroup(item.kind) !== group) return false;
    if (kind && item.kind !== kind) return false;
    if (status && item.status !== status) return false;
    return true;
  });
}
