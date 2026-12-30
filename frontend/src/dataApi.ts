import { reactive } from "vue";
import { APIError, formatError } from "./api";
import { errorText, resourceKey, scalarLabels } from "./dataWorkbench";
import { allPages, call, discoverModels, effectivePackage, isDenied, type Access } from "./workbench";
import { compact, samePackage, shortName, type Json, type Package } from "./workbenchDraft";

export const granted = (access: Access | null, action: string) => Boolean(access?.delegated.includes(action));

export function dataEnabled(access: Access, mapping: boolean) {
  return access.connected && granted(access, mapping ? "a5.catalog" : "c1.catalog");
}

export function dataError(e: unknown, denied = "当前账户没有执行该操作的权限。") {
  if (isDenied(e)) return (e as APIError).status === 401 ? "当前账户未登录或会话已失效。" : denied;
  if (e instanceof APIError && errorText(e.code)) return errorText(e.code) + (e.requestId ? `（请求编号：${e.requestId}）` : "");
  return formatError(e);
}

export const unknownOutcome = (e: unknown) =>
  !(e instanceof APIError) || e.code === "COMMIT_UNKNOWN" || (e.status >= 500 && e.code === "REQUEST_FAILED");

export const listSources = (kind = "") => allPages("/resources/catalog", compact({ section: "sources", kind }));
export const listResources = (filter: Json = {}) => allPages("/resources/catalog", compact({ section: "resources", ...filter }));

export async function findSource(id: string): Promise<Json> {
  const hit = (await call("/resources/catalog", { section: "sources", source_id: id })).items?.[0];
  if (!hit) throw new APIError(404, "ASSET_UNAVAILABLE", "数据源不存在或不可访问。");
  return hit;
}

// Reads need exact revisions, which only the catalog lists.
export async function findResource(id: string, sourceId = ""): Promise<{ row: Json; source: Json }> {
  const row = (await listResources({ source_id: sourceId })).items.find((r) => r.resource_id === id);
  if (!row) throw new APIError(404, "ASSET_UNAVAILABLE", "数据资源不存在或不可访问。");
  const source = await findSource(row.source_id);
  return { row: { ...row, source_revision: source.source_revision }, source };
}

export const readStructure = (row: Json) => call("/resources/resources/structure", resourceKey(row));

export async function shapesFor(resources: Json[]): Promise<Record<string, Json>> {
  const shapes = await Promise.all(resources.map((r) => readStructure({ ...r, resource_revision: r.revision })));
  return Object.fromEntries(shapes.map((s) => [s.resource_id, s]));
}

// ---------- models ----------

const assets = new Map<string, Promise<Json>>();
export function modelInfo(b1: Package): Promise<Json> {
  const k = `${b1.domain}/${b1.model}`;
  if (!assets.has(k)) {
    const p = call("/models/versions", { domain: b1.domain, model: b1.model });
    p.catch(() => assets.delete(k));
    assets.set(k, p);
  }
  return assets.get(k)!;
}

export async function runtimeKey(row: Json) {
  const info = await modelInfo(row.candidate.b1);
  if (!info.asset_id) throw new Error("本体模型尚未登记为资产。");
  return { asset_id: info.asset_id as string, mapping_id: row.mapping_id as string };
}

export async function liveModels() {
  const found = await Promise.all((await discoverModels()).map(async (m) => {
    const hit = await effectivePackage(m);
    return hit ? { name: m.name || m.model, pkg: hit.pkg } : null;
  }));
  return found.filter((m) => m !== null);
}

const labels = reactive<Record<string, string>>({});
const label = (iri: string, name: string) => { if (iri && name) labels[iri] = name; };
export const termName = (iri: string) => labels[iri] || shortName(iri);

export interface Term { iri: string; name: string; datatype?: string; target?: string }
export interface Members { fields: Term[]; links: Term[] }

const cache = new Map<string, Promise<any>>();
function once<T>(key: string, load: () => Promise<T>): Promise<T> {
  if (!cache.has(key)) {
    const p = load();
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return cache.get(key)!;
}
const pkgKey = (p: Package) => `${p.domain}/${p.model}/${p.version}/${p.digest}`;

export function classesOf(b1: Package): Promise<Term[]> {
  return once(pkgKey(b1), async () => (await allPages("/models/reference-candidates", { ...b1, position: "subject" })).items.filter((i) => samePackage(i.target, b1)).map((i) => {
    label(i.target.iri, i.name);
    return { iri: i.target.iri, name: i.name || shortName(i.target.iri) };
  }));
}

export function membersOf(b1: Package, iri: string): Promise<Members> {
  return once(pkgKey(b1) + "|" + iri, async () => {
    const start = { ...b1, source: "B1", iri, kind: "CLASS" };
    const page = await allPages("/models/reference-candidates", { ...b1, position: "reference", start });
    const out: Members = { fields: [], links: [] };
    for (const i of page.items) {
      if (!samePackage(i.field || i.step?.relation || {}, b1)) continue;
      if (i.field) {
        label(i.field.iri, i.name);
        out.fields.push({ iri: i.field.iri, name: i.name || shortName(i.field.iri), datatype: scalarLabels[i.datatype] ? i.datatype : "" });
      } else if (i.step?.direction === "OUTGOING" && samePackage(i.step.target, b1)) {
        label(i.step.relation.iri, i.name);
        label(i.step.target.iri, i.target_name);
        out.links.push({ iri: i.step.relation.iri, name: i.name || shortName(i.step.relation.iri), target: i.step.target.iri });
      }
    }
    return out;
  });
}

export async function learnTerms(c: Json) {
  const owners: string[] = c.graph ? [c.graph.start.iri, c.graph.end.iri] : (c.items || []).filter((i: Json) => i.kind === "CLASS").map((i: Json) => i.iri);
  await Promise.allSettled([classesOf(c.b1), ...[...new Set(owners)].map((o) => membersOf(c.b1, o))]);
}

export async function eachLimited<T>(items: T[], size: number, work: (item: T) => Promise<void>) {
  const queue = [...items];
  await Promise.all(Array.from({ length: Math.min(size, queue.length) }, async () => {
    for (let next = queue.shift(); next !== undefined; next = queue.shift()) await work(next);
  }));
}
