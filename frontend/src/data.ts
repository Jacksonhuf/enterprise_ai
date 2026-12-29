import type { CatalogItem } from "./catalog";

export type DataViewKind = "sources" | "tables" | "graphs";

const TABLE_TYPES = ["表", "视图", "table", "view"];
const GRAPH_TYPES = ["图集合", "graph", "graph_set", "collection"];

function token(item: CatalogItem) {
  return (item.resourceType || item.summary || "").toLowerCase();
}

export function dataViewOf(item: CatalogItem): DataViewKind {
  const value = token(item);
  if (TABLE_TYPES.some((entry) => value.includes(entry))) return "tables";
  if (GRAPH_TYPES.some((entry) => value.includes(entry))) return "graphs";
  return "sources";
}

export function isDocumentLibrary(item: CatalogItem | Record<string, unknown>) {
  const value = String(("resourceType" in item ? item.resourceType : "") || ("resource_type" in item ? item.resource_type : "") || ("source_type" in item ? item.source_type : "")).toLowerCase();
  return value.includes("文档") || value.includes("document");
}

export function displayResourceType(item: CatalogItem, view: DataViewKind) {
  if (item.resourceType) return item.resourceType;
  if (view === "tables") return "表";
  if (view === "graphs") return "图集合";
  return "—";
}

export function filterDataItems(items: CatalogItem[], view: DataViewKind, mapping: boolean) {
  if (mapping) return items.filter((item) => item.kind === "mapping");
  return items.filter((item) => item.kind === "data" && dataViewOf(item) === view);
}

export function physicalSources(items: CatalogItem[]) {
  return items.filter((item) => item.kind === "data" && dataViewOf(item) === "sources" && !isDocumentLibrary(item));
}

export function mappedResources(items: CatalogItem[]) {
  return items.filter((item) => item.kind === "data" && (dataViewOf(item) === "tables" || dataViewOf(item) === "graphs"));
}

export function sourcePort(type: string) {
  if (type === "Neo4j") return "7687";
  if (type === "MySQL") return "3306";
  return "";
}

export function mappingReady(input: { name: string; modelId: string; sourceId: string; resourceId: string; mappingType: string }) {
  return Boolean(input.name.trim() && input.modelId && input.sourceId && input.resourceId && input.mappingType);
}

export interface MappingLink {
  property: string;
  column: string;
}

export function factMappingError(input: { objectName: string; idColumn: string; iri: string; links: MappingLink[] }) {
  if (!input.objectName) return "请选择语义对象。";
  if (!input.idColumn.trim()) return "请填写物理标识列。";
  if (!input.iri.trim()) return "请填写业务标识模板。";
  if (!input.links.length || input.links.some((item) => !item.property.trim() || !item.column.trim())) return "请补齐映射项。";
  return "";
}
