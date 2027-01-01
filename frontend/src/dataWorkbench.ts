// Form models for the C1, A5 and C2 workbench contracts.
import { compact, packageOf, shortName, type Json, type Package } from "./workbenchDraft";

export const idPattern = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;
const hostPattern = /^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$/;
const credentialPattern = /^[A-Z][A-Z0-9_.-]{0,95}$/;
const locatorPattern = /^[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:\/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$/;
const columnPattern = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/;
const stemPattern = /^(?:urn:[A-Za-z0-9][A-Za-z0-9:._-]*\/|https:\/\/[A-Za-z0-9.-]+\/)(?:[A-Za-z0-9_-]+\/)*$/;

export const dataKinds: Record<string, string> = {
  MYSQL: "MySQL", NEO4J: "Neo4j", DOCUMENT: "文档库", RELATIONAL: "表或视图", GRAPH: "图数据",
  TABLE: "表", VIEW: "视图", HELD: "平台持有", REFERENCED: "引用源系统",
};
export const mappingKinds: Record<string, string> = { RELATIONAL: "关系映射", PROPERTY_GRAPH: "图映射" };
export const scalarLabels: Record<string, string> = { string: "文本", integer: "整数", decimal: "小数", boolean: "是/否", date: "日期", dateTime: "日期时间", time: "时间" };
export const graphScalars = ["string", "integer", "decimal", "date"];

export const dataTabs: Record<string, { label: string; kind: string; source: string }> = {
  sources: { label: "数据源", kind: "", source: "" },
  tables: { label: "数据表与视图", kind: "RELATIONAL", source: "MYSQL" },
  graphs: { label: "图数据", kind: "GRAPH", source: "NEO4J" },
  docs: { label: "文档", kind: "DOCUMENT", source: "DOCUMENT" },
};
export const tabOfKind = (kind: string) => Object.keys(dataTabs).find((t) => dataTabs[t].kind === kind) || "tables";
export const kindOfSource = (source: string) => Object.values(dataTabs).find((t) => t.source === source)?.kind || "";

export const runtimeLabels: Record<string, string> = {
  PREPARED: "已准备", FAILED: "失败", VALIDATED: "已验证", ACTIVE: "运行中", SUPERSEDED: "已替代", STALE: "已过期", INVALIDATED: "已失效",
};

const errorTexts: Record<string, string> = {
  ALREADY_EXISTS: "该标识已被使用，请更换标识。",
  SOURCE_DISABLED: "数据源已停用，请先启用数据源。",
  STRUCTURE_CHANGED: "数据结构已变化，请重新读取。",
  STRUCTURE_UNAVAILABLE: "暂时读不到数据结构，请确认数据源可访问且宿主已开放该范围。",
  CREDENTIAL_REQUIRED: "请填写凭据引用。",
  IMMUTABLE_KIND: "类型登记后不能修改。",
  INVALID_ASSOCIATION: "上游资源关联无效。",
  C1_VERSION_MISMATCH: "数据源或数据资源已更新，该映射引用的是旧版本，服务端不再返回其内容。",
  C1_STRUCTURE_MISMATCH: "数据结构已变化，与映射保存时不一致。",
  INVALID_C1_RESOURCE: "映射引用的数据源已停用或资源不可用。",
  B1_VERSION_MISMATCH: "映射引用的本体模型版本已不是当前生效版本。",
  ACTIVATION_CONFLICT: "运行配置已被其他操作更改，请刷新后重试。",
  ALREADY_PUBLISHED: "该版本已经发布。",
  FORMAL_REVISION_REVOKED: "该映射已撤销。",
  AUTHORIZATION_DENIED: "当前账户没有完成该步骤的权限。",
  ONTOP_UNAVAILABLE: "查询引擎暂不可用。",
  OPERATION_UNAVAILABLE: "执行过程中服务不可用。",
  ACTION_DENIED: "当前账户没有执行该操作的权限。",
};
export const errorText = (code?: string | null) => (code ? errorTexts[code] || "" : "");

const issueTexts: Record<string, string> = {
  MISSING_ITEMS: "至少配置一个业务对象", DUPLICATE_RESOURCE: "数据资源重复", DUPLICATE_ITEM: "映射项重复",
  SPLIT_SOURCE_REQUIRED: "同一映射只能使用同一数据源、同一数据库中的表", INVALID_TERM: "本体模型中没有该对象或属性",
  UNSUPPORTED_SEMANTIC_CONSTRAINT: "该属性在本体中缺少定义域或值域", INVALID_IRI_TEMPLATE: "标识前缀格式不正确",
  AMBIGUOUS_IRI_TEMPLATE: "各业务对象的标识前缀不能互相包含", INVALID_RESOURCE: "数据表不可用",
  INVALID_KEY: "标识列须为文本或整数", UNPROVEN_UNIQUE_KEY: "标识列须是非空的主键或唯一键",
  INVALID_ENDPOINT: "请选择有效的业务对象", DOMAIN_MISMATCH: "该属性不属于所选业务对象", RANGE_MISMATCH: "类型或目标对象与本体定义不一致",
  MISSING_COLUMN: "数据列不存在", TYPE_MISMATCH: "数据列类型与业务属性类型不一致", INVALID_FILTER: "筛选条件列须为文本",
  CROSS_SOURCE_JOIN: "不能跨数据源关联", INVALID_JOIN_COLUMNS: "关联列的数量或类型与标识列不一致",
  UNPROVEN_FOREIGN_KEY: "关联列缺少数据库外键证明", CARDINALITY_NOT_PROVEN: "单值关系要求起点关联列唯一",
  CARDINALITY_FORBIDDEN: "本体禁止使用该属性", CARDINALITY_CONFLICT: "本体中该属性的基数冲突",
  INVALID_GRAPH_ENDPOINT: "图节点标签或标识属性与图结构不一致", INVALID_GRAPH_EDGE: "图结构中没有这条关系",
  DUPLICATE_GRAPH_FIELD: "图属性重复", INVALID_GRAPH_FIELD: "图属性不存在或已作为标识属性", INVALID_GRAPH_OWNER: "关系属性不能对应业务属性",
};
export const issueText = (code: string) => issueTexts[code] || code;

// ---------- C1 ----------

export function newId(prefix: string) {
  return `${prefix}-${crypto.randomUUID().slice(0, 8)}`;
}

export function sourceKey(row: Json) {
  return { source_id: row.source_id, source_revision: row.source_revision };
}
export function resourceKey(row: Json) {
  return { ...sourceKey(row), resource_id: row.resource_id, resource_revision: row.resource_revision };
}

export function sourceBody(form: Json, revision?: number): Json {
  const doc = form.kind === "DOCUMENT";
  const body: Json = { source_id: form.source_id.trim(), kind: form.kind, title: form.title.trim() };
  if (!body.title) throw new Error("请填写数据源名称。");
  if (!idPattern.test(body.source_id)) throw new Error("标识只能包含字母、数字、点、下划线和连字符，并以字母或数字开头。");
  const host = String(form.host || "").trim();
  const ref = String(form.credential_ref || "").trim();
  if (!doc || host || form.port) {
    const port = Number(form.port);
    if (!hostPattern.test(host)) throw new Error("请填写有效的主机名或 IP 地址，不要包含协议和路径。");
    if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("端口须为 1–65535 的整数。");
    Object.assign(body, { host, port });
  }
  if (!doc && !ref) throw new Error("请填写凭据引用。");
  if (ref) {
    if (!credentialPattern.test(ref)) throw new Error("凭据引用由大写字母、数字、点、下划线和连字符组成，例如 SUPPLY.RO。请勿填写密码。");
    body.credential_ref = ref;
  }
  if (revision) body.expected_revision = revision;
  return body;
}

const locationFields: Record<string, string[]> = {
  RELATIONAL: ["database", "schema", "object_name", "object_type", "supply_mode", "description"],
  GRAPH: ["database", "subgraph", "load_batch_id", "supply_mode", "description"],
  DOCUMENT: ["storage_key", "document_type", "author", "external_id", "summary"],
};
export const locationLabels: Record<string, string> = {
  database: "数据库", schema: "Schema", object_name: "表或视图名", object_type: "对象类型", supply_mode: "供给方式", description: "说明",
  subgraph: "子图", load_batch_id: "加载批次", storage_key: "存储位置", document_type: "文档类型", author: "作者", external_id: "外部标识", summary: "摘要",
};
export const fieldsFor = (kind: string) => locationFields[kind] || [];
const requiredFields: Record<string, string[]> = { RELATIONAL: ["database", "object_name", "object_type", "supply_mode"], GRAPH: ["database", "subgraph"], DOCUMENT: ["storage_key"] };
export const isRequired = (kind: string, field: string) => (requiredFields[kind] || []).includes(field);

export function resourceBody(kind: string, form: Json, source: Json, revision?: number): Json {
  const id = String(form.resource_id || "").trim();
  const title = String(form.title || "").trim();
  if (!source?.source_id) throw new Error("请选择所属数据源。");
  if (!title) throw new Error("请填写名称。");
  if (!idPattern.test(id)) throw new Error("标识只能包含字母、数字、点、下划线和连字符，并以字母或数字开头。");
  const location = compact(Object.fromEntries(fieldsFor(kind).map((k) => [k, String(form.location[k] ?? "").trim()])));
  for (const k of requiredFields[kind] || []) if (!location[k]) throw new Error(`请填写${locationLabels[k]}。`);
  if (location.load_batch_id && !idPattern.test(location.load_batch_id)) throw new Error("加载批次只能包含字母、数字、点、下划线和连字符。");
  if (location.storage_key && !locatorPattern.test(location.storage_key)) throw new Error("存储位置须为相对路径，例如 docs/guide.pdf。");
  return compact({ ...sourceKey(source), resource_id: id, title, location, origins: form.origins || [], expected_revision: revision });
}

// ---------- A5 ----------

const mysqlTypes: Record<string, string> = {};
for (const [scalar, names] of Object.entries({
  string: "char varchar tinytext text mediumtext longtext enum set json",
  integer: "tinyint smallint mediumint int integer bigint year",
  decimal: "decimal numeric float double real",
  dateTime: "datetime timestamp", boolean: "bool boolean bit", date: "date", time: "time",
})) for (const n of names.split(" ")) mysqlTypes[n] = scalar;

export const scalarOf = (column?: Json) => (column ? mysqlTypes[String(column.data_type).toLowerCase()] || "" : "");
export const mappable = (column: Json) => columnPattern.test(column.name) && Boolean(scalarOf(column));

export function fits(datatype: string, column?: Json) {
  const s = scalarOf(column);
  return Boolean(s) && (!datatype || s === datatype || (datatype === "boolean" && s === "integer"));
}

export function keyChoices(shape?: Json): string[][] {
  if (!shape) return [];
  const byName = new Map<string, Json>((shape.columns || []).map((c: Json) => [c.name, c]));
  const all: string[][] = [shape.primary_key || []];
  for (const u of shape.unique_keys || []) if (u.columns.every((c: Json) => c.prefix == null)) all.push(u.columns.map((c: Json) => c.name));
  const seen = new Set<string>();
  return all.filter((keys) => {
    const id = keys.join(",");
    if (!keys.length || keys.length > 8 || seen.has(id)) return false;
    seen.add(id);
    return keys.every((k) => !byName.get(k)?.nullable && ["string", "integer"].includes(scalarOf(byName.get(k))));
  });
}

export function defaultStem(iri: string) {
  const name = shortName(iri).replace(/[^A-Za-z0-9_-]/g, "_").toLowerCase() || "item";
  const space = iri.slice(0, iri.length - shortName(iri).length);
  const host = /^https:\/\/([A-Za-z0-9.-]+)\//.exec(space)?.[1];
  const urn = /^urn:([A-Za-z0-9][A-Za-z0-9:._-]*?)[:/#]+$/.exec(space)?.[1];
  return host ? `https://${host}/id/${name}/` : `urn:${urn || "cognara"}/${name}/`;
}
export const templateOf = (stem: string, keys: string[]) => stem + keys.map((k) => `{${k}}`).join("/");

export interface ObjectForm { id: string; iri: string; resource: string; keys: string[]; stem: string; raw: Json }
export interface FieldForm { id: string; subject: string; iri: string; column: string; datatype: string; raw: Json }
export interface LinkForm { id: string; subject: string; object: string; iri: string; via: string; from: string[]; to: string[]; raw: Json }
export interface GraphForm { resource: string; start: string; end: string; predicate: string; edge: string; fields: Json[] }
export interface MappingForm {
  id: string; name: string; description: string; kind: string; b1: Package | null;
  objects: ObjectForm[]; fields: FieldForm[]; links: LinkForm[]; graph: GraphForm; raw: Json;
}

export function emptyMapping(kind: string): MappingForm {
  return {
    id: newId("map"), name: "", description: "", kind, b1: null, objects: [], fields: [], links: [], raw: {},
    graph: { resource: "", start: "", end: "", predicate: "", edge: "", fields: [] },
  };
}

export function itemId(form: MappingForm, iri: string) {
  const stem = shortName(iri).replace(/[^A-Za-z0-9._-]/g, "_").replace(/^[^A-Za-z0-9]+/, "").slice(0, 56) || "item";
  const used = new Set([...form.objects, ...form.fields, ...form.links].map((i) => i.id));
  let id = stem;
  for (let n = 2; used.has(id); n++) id = `${stem}_${n}`;
  return id;
}

// An edge is stored from the semantic start to the semantic end.
export const edgeKey = (start: string, relationship: string, end: string, direction: string) => JSON.stringify([start, relationship, end, direction]);
export function edgeChoices(manifest?: Json) {
  return (manifest?.edges || []).flatMap((e: Json) => [
    { key: edgeKey(e.start, e.relationship, e.end, "OUT"), start: e.start, end: e.end, label: `${e.start} —${e.relationship}→ ${e.end}`, properties: e.properties },
    ...(e.start === e.end ? [] : [{ key: edgeKey(e.end, e.relationship, e.start, "IN"), start: e.end, end: e.start, label: `${e.end} ←${e.relationship}— ${e.start}`, properties: e.properties }]),
  ]) as { key: string; start: string; end: string; label: string; properties: string[] }[];
}

export function readMapping(id: string, c: Json): MappingForm {
  const form = { ...emptyMapping(c.kind), id, name: c.name, description: c.description || "", b1: packageOf(c.b1), raw: c };
  for (const i of c.items || []) {
    if (i.kind === "CLASS") form.objects.push({ id: i.item_id, iri: i.iri, resource: i.resource_id, keys: [...i.keys], stem: i.template.split("{")[0], raw: i });
    else if (i.kind === "DATA_PROPERTY") form.fields.push({ id: i.item_id, subject: i.subject, iri: i.iri, column: i.column, datatype: i.datatype, raw: i });
    else form.links.push({ id: i.item_id, subject: i.subject, object: i.object, iri: i.iri, via: i.via, from: [...i.subject_columns], to: [...i.object_columns], raw: i });
  }
  const g = c.graph;
  if (g) form.graph = { resource: c.resources[0].resource_id, start: g.start.iri, end: g.end.iri, predicate: g.predicate, edge: edgeKey(g.start.label, g.relationship, g.end.label, g.direction), fields: g.fields.map((f: Json) => ({ ...f, iri: f.iri || "" })) };
  return form;
}

export function usedResources(form: MappingForm): string[] {
  if (form.kind === "PROPERTY_GRAPH") return form.graph.resource ? [form.graph.resource] : [];
  return [...new Set([...form.objects.map((o) => o.resource), ...form.links.map((l) => l.via)].filter(Boolean))];
}

export function removeObject(form: MappingForm, id: string) {
  form.objects = form.objects.filter((o) => o.id !== id);
  form.fields = form.fields.filter((f) => f.subject !== id);
  form.links = form.links.filter((l) => l.subject !== id && l.object !== id);
}

export function mappingBody(form: MappingForm, shapes: Record<string, Json>, revision?: number): Json {
  const name = form.name.trim();
  if (!name) throw new Error("请填写映射名称。");
  if (!idPattern.test(form.id.trim())) throw new Error("标识只能包含字母、数字、点、下划线和连字符，并以字母或数字开头。");
  if (!form.b1) throw new Error("请选择本体模型。");
  const used = usedResources(form);
  for (const r of used) if (!shapes[r]) throw new Error("数据结构尚未读取，请稍后重试或重新选择数据资源。");
  const resources = used.map((r) => ({ resource_id: r, source_id: shapes[r].source_id, revision: shapes[r].resource_revision, source_revision: shapes[r].source_revision }));
  const selections = Object.fromEntries(used.map((r) => [r, shapes[r].digest]));
  const candidate: Json = {
    ...form.raw, name, description: form.description.trim(), kind: form.kind, b1: form.b1, resources,
    associations: (form.raw.associations || []).filter((a: Json) => used.includes(a.resource_id)),
  };
  if (form.kind === "PROPERTY_GRAPH") {
    const g = form.graph;
    const m = shapes[g.resource];
    if (!m) throw new Error("请选择图数据。");
    if (!g.start || !g.predicate || !g.end) throw new Error("请选择起点对象和业务关系。");
    if (!g.edge) throw new Error("请选择对应的图关系。");
    const [start, relationship, end, direction] = JSON.parse(g.edge);
    const node = (iri: string, label: string) => {
      const n = m.nodes.find((x: Json) => x.label === label);
      if (!n) throw new Error("图结构已变化，请重新选择图关系。");
      return { iri, label, keys: n.keys };
    };
    const fields = g.fields.map((f) => {
      if (!f.name || !f.datatype || (f.owner !== "EDGE" && !f.iri)) throw new Error("请补齐图属性映射。");
      return { owner: f.owner, name: f.name, datatype: f.datatype, iri: f.owner === "EDGE" ? null : f.iri };
    });
    candidate.items = [];
    candidate.graph = { manifest_digest: m.digest, load_batch_id: m.load_batch_id, start: node(g.start, start), end: node(g.end, end), predicate: g.predicate, relationship, direction, fields };
  } else {
    if (!form.objects.length) throw new Error("请至少添加一个业务对象。");
    const items: Json[] = [];
    for (const o of form.objects) {
      if (!o.iri || !o.resource) throw new Error("请为每个业务对象选择语义对象和数据表。");
      if (!o.keys.length) throw new Error("请选择标识列。");
      if (!stemPattern.test(o.stem)) throw new Error("标识前缀须形如 urn:example/order/ 或 https://example.com/order/，并以 / 结尾。");
      items.push({ ...o.raw, kind: "CLASS", item_id: o.id, iri: o.iri, resource_id: o.resource, keys: o.keys, template: templateOf(o.stem, o.keys) });
    }
    for (const f of form.fields) {
      if (!f.iri || !f.column) throw new Error("请补齐属性映射。");
      const owner = form.objects.find((o) => o.id === f.subject)!;
      const scalar = scalarOf(shapes[owner.resource].columns.find((c: Json) => c.name === f.column));
      const datatype = f.datatype || scalar;
      if (!datatype) throw new Error(`数据列 ${f.column} 的类型不受支持。`);
      items.push({ ...f.raw, kind: "DATA_PROPERTY", item_id: f.id, iri: f.iri, subject: f.subject, column: f.column, datatype,
        conversion: datatype === "boolean" && scalar === "integer" ? "INT01_BOOLEAN" : "IDENTITY" });
    }
    for (const l of form.links) {
      if (!l.iri || !l.object || !l.via || [...l.from, ...l.to].some((c) => !c)) throw new Error("请补齐关系映射。");
      items.push({ ...l.raw, kind: "OBJECT_PROPERTY", item_id: l.id, iri: l.iri, subject: l.subject, object: l.object, via: l.via, subject_columns: l.from, object_columns: l.to });
    }
    candidate.items = items;
  }
  return compact({ mapping_id: form.id.trim(), candidate, selections, expected_revision: revision });
}

// ---------- release and C2 ----------

export function releaseLabel(row: Json) {
  const f = row.formal;
  if (!f) return "未发布";
  if (f.status === "REVOKED") return "已撤销";
  return f.revision === row.revision ? "已发布" : `已发布 v${f.revision}`;
}
export function runtimeLabel(runtime?: Json | null) {
  if (!runtime) return "—";
  return runtime.current ? runtimeLabels[runtime.current.status] || runtime.current.status : "未启用";
}
export function tone(label: string) {
  if (["已发布", "运行中", "已启用"].includes(label)) return "";
  if (["已撤销", "已停用", "未启用", "已替代", "已失效"].includes(label)) return "inactive";
  return "pending";
}

export const actionLabels: Record<string, string> = { PUBLISH_ENABLE: "发布并启用", PUBLISH: "仅发布", ENABLE: "启用运行", PUBLISH_GRAPH: "发布", REVOKE: "撤销发布" };

export function releaseActions(row: Json, runtime: Json | null, can: (action: string) => boolean): string[] {
  const live = row.formal?.status === "PUBLISHED";
  const current = live && row.formal.revision === row.revision;
  const out: string[] = [];
  const publish = can("a5.publish") && can("a5.validate");
  const enable = can("c2.activate") && can("a5.validate") && Boolean(runtime);
  if (row.candidate.kind === "PROPERTY_GRAPH") {
    if (!current && publish && row.candidate.graph) out.push("PUBLISH_GRAPH");
  } else if (runtime) {
    if (!current && publish && enable) out.push("PUBLISH_ENABLE");
    if (!current && publish) out.push("PUBLISH");
    const running = runtime.current?.status === "ACTIVE" && runtime.current.mapping_revision === row.revision;
    if (current && enable && !running) out.push("ENABLE");
  }
  if (live && can("a5.revoke")) out.push("REVOKE");
  return out;
}

export function intentFor(action: string, key: Json, row: Json, generation: number, before: Json | null, now = Date.now()): Json {
  return compact({
    action, operation_id: crypto.randomUUID().replace(/-/g, ""), key, revision: row.revision, mapping_digest: row.mapping_digest,
    expected_generation: generation, before: action === "PUBLISH_GRAPH" ? null : before,
    expires_at: new Date(now + 5 * 60_000).toISOString(),
  });
}

export function receiptText(action: string, r: Json): { ok: boolean; text: string } {
  const why = r.failure_code ? errorText(r.failure_code) || `原因：${r.failure_code}` : "";
  if (r.status === "ENABLED") return { ok: true, text: "映射已发布，运行配置已启用。" };
  if (r.status === "PUBLISHED" || (r.status === "PUBLISHED_NOT_ENABLED" && action === "PUBLISH")) return { ok: true, text: "映射已发布。" };
  if (r.status === "PUBLISHED_NOT_ENABLED") return { ok: false, text: `映射已发布，但运行配置未启用。${why}` };
  if (r.status === "NOT_PUBLISHED") return { ok: false, text: r.finished ? `映射未发布。${why}` : "操作仍在进行，请稍后刷新。" };
  return { ok: false, text: `暂时无法确认操作结果。${errorText(r.read_error)}` };
}
