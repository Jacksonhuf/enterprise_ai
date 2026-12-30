import { authoring } from "./authoring";
import type { CatalogItem } from "./catalog";
export interface TermSourceItem {
  id: string;
  name: string;
  group: "对象" | "属性" | "指标";
  version?: string;
  description?: string;
}
import { entityDescription, entityName, isClass, localName, objectAttributes, objectRelations, type GraphEdge, type OntologyEntity } from "./ontology";

export interface BusinessObject {
  id: string;
  name: string;
  hint: string;
  description: string;
  version: string;
  modelId: string;
  domain: string;
}

export interface ModelBundle {
  modelId: string;
  domain: string;
  version: string;
  entities: OntologyEntity[];
}

export function classObjects(model: CatalogItem, version: string, entities: OntologyEntity[]): BusinessObject[] {
  return entities.filter(isClass).map((entity) => ({
    id: entity.iri,
    name: entityName(entity),
    hint: localName(entity.iri),
    description: entityDescription(entity),
    version,
    modelId: model.id,
    domain: model.domain,
  }));
}

export function termNameSources(object: BusinessObject, entities: OntologyEntity[], metrics: CatalogItem[]): TermSourceItem[] {
  const found: TermSourceItem[] = [
    { id: object.id, name: object.name, group: "对象", version: object.version, description: object.description },
  ];
  for (const attr of objectAttributes(object.id, entities)) {
    found.push({
      id: attr.iri,
      name: attr.name,
      group: "属性",
      version: object.version,
      description: attr.description,
    });
  }
  for (const item of metrics) {
    if (item.kind !== "metrics" || item.status !== "已生效") continue;
    if (item.subject && item.subject !== object.name && item.subject !== object.id && item.subject !== object.hint) continue;
    found.push({
      id: item.id,
      name: item.name,
      group: "指标",
      version: item.version && item.version !== "—" ? item.version : "",
      description: item.summary,
    });
  }
  return found;
}

export function matchTermSource(sources: TermSourceItem[], sourceId: string) {
  if (!sourceId) return null;
  return sources.find((item) => item.id === sourceId || localName(item.id) === localName(sourceId)) || null;
}

export function termSourceLine(item: TermSourceItem | null, fallback: { kind?: string; name?: string; id?: string; version?: string } = {}) {
  const kind = item?.group || fallback.kind || "";
  const name = item?.name || fallback.name || "";
  const ident = item ? localName(item.id) : fallback.id ? localName(fallback.id) : "";
  const version = item?.version || fallback.version || "";
  return [kind, name, ident, version].filter(Boolean).filter((part, index, list) => part !== list[index - 1]).join(" · ");
}

export function mappingProperties(objectIri: string, entities: OntologyEntity[], edges: GraphEdge[] = []) {
  const attrs = objectAttributes(objectIri, entities).map((item) => ({ id: item.iri, name: item.name, relation: false, target: "" }));
  const rels = objectRelations(objectIri, entities, edges).map((item) => ({ id: item.iri, name: item.name, relation: true, target: item.target || "" }));
  const seen = new Set<string>();
  return [...attrs, ...rels].filter((item) => {
    if (!item.id || seen.has(item.id)) return false;
    seen.add(item.id);
    return true;
  });
}

export interface FieldRow {
  name: string;
  type: string;
  description: string;
}

export function fieldRows(detail: Record<string, unknown>): FieldRow[] {
  const raw = detail.fields || detail.columns || detail.structure;
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  const rows: FieldRow[] = [];
  for (const item of raw) {
    const row = typeof item === "string" ? { name: item } : (item as Record<string, unknown>);
    const name = String(row.name || row.field || row.column || row.label || (typeof item === "string" ? item : ""));
    if (!name || seen.has(name)) continue;
    seen.add(name);
    rows.push({
      name,
      type: String(row.type || row.datatype || ""),
      description: String(row.description || row.comment || row.summary || ""),
    });
  }
  return rows;
}

export function fieldNames(detail: Record<string, unknown>) {
  return fieldRows(detail).map((item) => item.name);
}

async function resolveVersion(model: CatalogItem) {
  if (model.version && model.version !== "—") return model.version;
  const page = await authoring<{ versions?: string[] }>("/model-versions", { domain: model.domain, model: model.id, after: "" });
  const versions = page.versions || [];
  return versions[versions.length - 1] || "";
}

export async function loadModelBundle(model: CatalogItem): Promise<ModelBundle> {
  const version = await resolveVersion(model);
  if (!version) return { modelId: model.id, domain: model.domain, version: "", entities: [] };
  const page = await authoring<{ entities?: OntologyEntity[] }>("/version-browser", {
    domain: model.domain,
    model: model.id,
    version,
    after: "",
  });
  return { modelId: model.id, domain: model.domain, version, entities: page.entities || [] };
}

export async function loadBusinessObjects(models: CatalogItem[], domain = "") {
  const picked = models.filter((item) => item.kind === "ontology" && (!domain || item.domain === domain));
  const objects: BusinessObject[] = [];
  const bundles = new Map<string, ModelBundle>();
  const errors: string[] = [];
  for (const model of picked) {
    try {
      const bundle = await loadModelBundle(model);
      bundles.set(model.id, bundle);
      objects.push(...classObjects(model, bundle.version, bundle.entities));
    } catch (cause) {
      errors.push(cause instanceof Error ? cause.message : String(cause));
    }
  }
  if (!objects.length && errors.length && errors.length === picked.length) {
    throw new Error(errors[0]);
  }
  return { objects, bundles };
}
