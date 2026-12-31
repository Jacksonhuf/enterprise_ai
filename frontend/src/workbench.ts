import { reactive } from "vue";
import { loadAllCatalog } from "./catalog";
import { api, APIError, credential, formatError, workbench } from "./api";
import {
  collectRefs, compact, packageOf, queryBody, refKey, refKind, refVersion, samePackage, sameRef, shortName, specs, tokenPattern,
  type Base, type Json, type Package, type Ref, type Spec,
} from "./workbenchDraft";

export interface Access {
  connected: boolean;
  direct: string[];
  delegated: string[];
}

const offline: Access = { connected: false, direct: [], delegated: [] };
let cached: { who: string; at: number; value: Promise<Access> } | null = null;

export function loadAccess(): Promise<Access> {
  const who = credential();
  if (!who) return Promise.resolve(offline);
  if (cached && cached.who === who && Date.now() - cached.at < 15000) return cached.value;
  const value = api<Access>("/api/v1/cognitive/workbench/v1/access")
    .then((data) => ({ connected: data?.connected === true, direct: data.direct || [], delegated: data.delegated || [] }))
    .catch(() => {
      cached = null;
      return offline;
    });
  cached = { who, at: Date.now(), value };
  return value;
}

export function holds(access: Access, spec: Spec, action: string) {
  return (spec.group === "terms" ? access.direct : access.delegated).includes(action);
}

// Without an explicit workbench grant the pages keep using the catalog views.
export function enabled(access: Access, spec: Spec | undefined) {
  return Boolean(spec) && access.connected && (holds(access, spec!, "draft.formal.read") || holds(access, spec!, "draft.create"));
}

export function call<T = Json>(path: string, body: unknown = {}) {
  return workbench<T>(path, body);
}

export function isDenied(error: unknown) {
  return error instanceof APIError && (error.status === 401 || error.status === 403);
}

export function isConflict(error: unknown) {
  return error instanceof APIError && error.status === 409 && !["TERM_CONFLICT", "IDEMPOTENCY_CONFLICT"].includes(error.code);
}

export function explain(error: unknown) {
  if (error instanceof APIError && error.code === "BINDING_REQUIRED") {
    return `${error.message} 来源审核、执行绑定或执行能力尚未就绪，工作稿已保留。（${error.code}${error.requestId ? "，请求编号：" + error.requestId : ""}）`;
  }
  return formatError(error);
}

// A write whose outcome is unknown is replayed with the same key and body.
export class Writer {
  pending: { path: string; body: string; key: string } | null = null;

  async send<T = Json>(path: string, body: unknown): Promise<T> {
    const text = JSON.stringify(body);
    if (this.pending && (this.pending.path !== path || this.pending.body !== text)) {
      throw new Error("上一次提交的结果尚未确认，请先重试原操作。");
    }
    this.pending ||= { path, body: text, key: crypto.randomUUID() };
    try {
      const out = await workbench<T>(path, JSON.parse(text), this.pending.key);
      this.pending = null;
      return out;
    } catch (error) {
      const unknown = !(error instanceof APIError) || error.code === "COMMIT_UNKNOWN" || (error.status >= 500 && error.code === "REQUEST_FAILED");
      if (!unknown) this.pending = null;
      throw error;
    }
  }

  retry<T = Json>() {
    if (!this.pending) throw new Error("没有待确认的操作。");
    return this.send<T>(this.pending.path, JSON.parse(this.pending.body));
  }
}

export async function allPages(path: string, body: Json, wrap: (page: Json) => Json = (page) => page, max = 10) {
  const items: Json[] = [];
  let first: Json = {};
  for (let i = 0; i < max; i++) {
    const page = await call(path, wrap({ ...body, offset: items.length, limit: 100 }));
    if (!i) first = page;
    items.push(...(page.items || []));
    if (!page.items?.length || items.length >= (page.total ?? 0)) return { ...first, items, truncated: false };
  }
  return { ...first, items, truncated: true };
}

// ---------- models ----------

export interface ModelInfo {
  domain: string;
  model: string;
  name: string;
}

export async function discoverModels(): Promise<ModelInfo[]> {
  const out: ModelInfo[] = [];
  let after = "";
  for (let i = 0; i < 20; i++) {
    const page = await call("/models/discover", compact({ after }));
    out.push(...(page.items || []));
    if (!page.next_after || page.next_after === after) break;
    after = page.next_after;
  }
  return out;
}

export async function effectivePackage(model: ModelInfo): Promise<{ pkg: Package; assetId: string } | null> {
  let after = "";
  for (let i = 0; i < 20; i++) {
    const page = await call("/models/versions", compact({ domain: model.domain, model: model.model, after }));
    const hit = (page.items || []).find((v: Json) => v.display_status === "EFFECTIVE");
    if (hit) return { pkg: { domain: model.domain, model: model.model, version: hit.version, digest: hit.digest }, assetId: page.asset_id };
    if (!page.next_after) break;
    after = page.next_after;
  }
  return null;
}

// ---------- names ----------

const names = reactive<Record<string, string>>({});

export function remember(ref: Ref | undefined, name: string) {
  if (ref && name) names[refKey(ref)] = name;
}

export function nameOf(ref: Ref) {
  return names[refKey(ref)] || (ref.source === "B1" ? shortName(ref.iri) : String(ref.object_id || ref.resource_id || "").slice(0, 12));
}

export function known(ref: Ref) {
  return Boolean(names[refKey(ref)]);
}

export function refLabel(ref: Ref) {
  return `${nameOf(ref)} · ${refVersion(ref)}`;
}

export function candidatesPath(spec: Spec) {
  return spec.group === "metrics" || spec.group === "rules" ? `/${spec.group}/reference-candidates` : "/models/reference-candidates";
}

export async function subjects(spec: Spec, domain: string, position = "insights"): Promise<Ref[]> {
  const models = (await discoverModels()).filter((m) => m.domain === domain);
  const out: Ref[] = [];
  for (const model of models) {
    const found = await effectivePackage(model);
    if (!found) continue;
    const page = spec.group === "knowledge"
      ? await allPages("/knowledge/reference-candidates", { ...found.pkg, position: "reference" }, (selection) => ({ kind: spec.code, position, selection }))
      : await allPages(candidatesPath(spec), { ...found.pkg, position: "subject" });
    for (const item of page.items) {
      remember(item.target, item.name);
      out.push(item.target);
    }
  }
  return out;
}

export async function fieldsOf(spec: Spec, start: Ref, position: string, steps: Json[] = []) {
  const body = spec.group === "knowledge"
    ? await allPages("/knowledge/reference-candidates", { ...packageOf(start), start, position: "reference", kind: "DATATYPE_PROPERTY" }, (selection) => ({ kind: spec.code, position, selection }))
    : await allPages(candidatesPath(spec), { ...packageOf(start), start, position, steps });
  for (const item of body.items) {
    if (item.field) remember(item.field, item.name);
    if (item.step) {
      remember(item.step.relation, item.name);
      remember(item.step.target, item.target_name);
    }
  }
  return body.items;
}

async function resolveB1(ref: Ref) {
  const pkg = packageOf(ref);
  if (ref.kind === "CLASS") {
    const view = await call("/models/browse", { ...pkg, center_iri: ref.iri });
    if (view.detail?.iri === ref.iri) remember(ref, view.detail.name);
    return;
  }
  const view = await call("/models/browse", { ...pkg, query: String(ref.iri).slice(0, 160) });
  const find = (tree: Json) => [...(tree?.properties?.items || []), ...(tree?.unassigned?.items || [])].find((p: Json) => p.iri === ref.iri);
  let hit = find(view.tree);
  for (const owner of (view.tree?.classes?.items || []).slice(1, 6)) {
    if (hit) break;
    hit = find((await call("/models/browse", { ...pkg, center_iri: owner.iri })).tree);
  }
  if (hit) remember(ref, hit.name);
}

export async function findFormal(ref: Ref, domain: string): Promise<Json | null> {
  const spec = specs[refKind(ref)];
  if (!spec) return null;
  const page = await allPages(`/${spec.group}/search`, queryBody(spec, domain));
  return page.items.find((item) => item.object_id === ref.object_id) || null;
}

// Names are display only; unresolved references keep their identifier.
export async function resolveNames(value: unknown, domain: string) {
  const missing = new Map<string, Ref>();
  for (const ref of collectRefs(value)) if (!known(ref)) missing.set(refKey(ref), ref);
  const lists = new Map<string, Promise<Json[]>>();
  await Promise.allSettled([...missing.values()].map(async (ref) => {
    if (ref.source === "B1") return resolveB1(ref);
    const kind = refKind(ref);
    const spec = specs[kind];
    if (!spec || !domain) return;
    if (!lists.has(kind)) lists.set(kind, allPages(`/${spec.group}/search`, queryBody(spec, domain)).then((p) => p.items));
    const hit = (await lists.get(kind)!).find((item) => item.object_id === ref.object_id);
    if (hit) remember(ref, hit.name);
  }));
}

// ---------- records ----------

export async function versionsOf(spec: Spec, assetId: string): Promise<Json[]> {
  const out: Json[] = [];
  let after = 0;
  for (let i = 0; i < 10; i++) {
    const page = await call(`/${spec.group}/versions`, { asset_id: assetId, after_revision: after, limit: 100 });
    out.push(...(page.items || []));
    if (!page.next_after) break;
    after = page.next_after;
  }
  return out;
}

export function latest(versions: Json[]): Json | undefined {
  return versions.find((v) => v.display_status === "EFFECTIVE") || versions[versions.length - 1];
}

export function readRecord(spec: Spec, target: Base | { draft_id: string }) {
  return call(`/${spec.group}/read`, target);
}

export interface MappingChoice {
  ref: Json;
  name: string;
  candidate: Json;
}

export async function publishedMappings(subject: Ref): Promise<MappingChoice[]> {
  const page = await allPages("/mappings/catalog", { kind: "RELATIONAL" }, undefined, 2);
  const rows = await Promise.allSettled(page.items.map(async (item) => {
    let row = await call("/mappings/read", { mapping_id: item.mapping_id });
    if (row.formal?.status !== "PUBLISHED") return null;
    if (row.formal.revision !== row.revision) row = await call("/mappings/read", { mapping_id: item.mapping_id, revision: row.formal.revision });
    if (!row.candidate?.b1 || !samePackage(row.candidate.b1, subject)) return null;
    return {
      ref: { mapping_id: row.mapping_id, revision: row.revision, mapping_digest: row.mapping_digest, generation: row.formal.generation },
      name: row.name, candidate: row.candidate,
    };
  }));
  const failed = rows.find((r) => r.status === "rejected") as PromiseRejectedResult | undefined;
  if (failed && rows.every((r) => r.status === "rejected")) throw failed.reason;
  return rows.flatMap((r) => (r.status === "fulfilled" && r.value ? [r.value] : []));
}

export async function metricView(ref: Ref, domain: string) {
  const hit = await findFormal(ref, domain);
  if (!hit || hit.base.digest !== ref.digest) return null;
  const view = await readRecord(specs.metrics, hit.base);
  return !view.binding?.metric || sameRef(view.binding.metric, ref) ? view : null;
}

export async function domainsFor(): Promise<string[]> {
  try {
    const found = [...new Set((await discoverModels()).map((m) => m.domain))];
    if (found.length) return found.sort();
  } catch (e) {
    if (!isDenied(e)) throw e;
  }
  const page = await loadAllCatalog("", 20, 10);
  return [...new Set(page.items.map((i) => i.domain).filter((d) => tokenPattern.test(d)))].sort();
}

export function learnNames(view: Json) {
  if (view.subject && view.subject_name) remember(view.subject, view.subject_name);
  if (view.name_source?.target && view.name) remember(view.name_source.target, view.name);
  for (const d of view.dependencies || []) remember(d.reference, d.name);
  return resolveNames([view.subject, view.name_source, view.form, view.references], view.domain || view.form?.domain || "");
}
