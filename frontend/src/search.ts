export interface SearchableAsset {
  name: string;
  id?: string;
  summary?: string;
  aliases?: string[];
}

export interface SearchHit {
  nameHit: boolean;
  field: string;
  snippet: string;
}

function includes(value: string, query: string) {
  return value.toLowerCase().includes(query.toLowerCase());
}

export function assetSearchHit(item: SearchableAsset, query: string): SearchHit | null {
  const text = query.trim();
  if (!text) return { nameHit: false, field: "", snippet: "" };
  if (includes(item.name, text)) return { nameHit: true, field: "资产名称", snippet: item.name };
  const alias = (item.aliases || []).find((entry) => includes(entry, text));
  if (alias) return { nameHit: false, field: "别名", snippet: alias };
  if (item.id && includes(item.id, text)) return { nameHit: false, field: "标识", snippet: item.id };
  if (item.summary && includes(item.summary, text)) return { nameHit: false, field: "描述", snippet: item.summary };
  return null;
}

export function moreFilterCount(owner: string, period: string) {
  return (owner ? 1 : 0) + (period ? 1 : 0);
}

export const SEARCH_DEBOUNCE_MS = 300;

export function queryText(value: string) {
  return value.trim();
}

export function foldSearch(value: string) {
  return value.normalize("NFKC").toLowerCase();
}

export function matchRank(haystack: string, query: string) {
  const text = foldSearch(haystack);
  const needle = foldSearch(query.trim());
  if (!needle) return 0;
  if (text === needle) return 0;
  if (text.startsWith(needle)) return 1;
  if (text.includes(needle)) return 2;
  return 9;
}
