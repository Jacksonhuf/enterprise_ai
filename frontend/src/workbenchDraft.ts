// Form models for the V0.14 professional workbench contracts.
export type Json = Record<string, any>;

export interface Base {
  asset_id: string;
  revision: number;
  digest: string;
  lifecycle_revision: number;
}

export interface Package {
  domain: string;
  model: string;
  version: string;
  digest: string;
}

export interface Ref {
  source: "B1" | "B2" | "B3" | "C1";
  kind?: string;
  domain?: string;
  model?: string;
  version?: string;
  iri?: string;
  object_id?: string;
  revision?: number;
  digest?: string;
  [key: string]: unknown;
}

export interface Step {
  relation: Ref;
  direction: string;
  target: Ref;
}

export interface FieldPath {
  steps?: Step[];
  field?: Ref;
  unresolved?: string;
}

export interface Issue {
  path: string;
  code: string;
  message?: string;
}

export type Group = "terms" | "metrics" | "rules" | "knowledge";

export interface Spec {
  group: Group;
  code: string;
}

export const specs: Record<string, Spec> = {
  terms: { group: "terms", code: "B2_TERM" },
  metrics: { group: "metrics", code: "B2_METRIC" },
  rules: { group: "rules", code: "B2_RULE" },
  experiences: { group: "knowledge", code: "B31_EXPERIENCE" },
  reasoning: { group: "knowledge", code: "B33_JUDGMENT" },
  decisions: { group: "knowledge", code: "B34_DECISION" },
  actions: { group: "knowledge", code: "B35_ACTION" },
};

export const tokenPattern = /^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/;
export const professionalDraftNotice = "该类型的专业工作稿接口尚未接入当前网关，本次没有提交。";

export function clone<T>(value: T): T {
  return value === undefined ? value : JSON.parse(JSON.stringify(value));
}

export function compact<T extends Json>(value: T): T {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined && v !== null && v !== "")) as T;
}

export function shortName(iri = "") {
  const cut = Math.max(iri.lastIndexOf("#"), iri.lastIndexOf("/"), iri.lastIndexOf(":"));
  return cut >= 0 && cut < iri.length - 1 ? iri.slice(cut + 1) : iri;
}

export function refKey(ref?: Ref | null) {
  if (!ref) return "";
  if (ref.source === "B1") return ["B1", ref.domain, ref.model, ref.version, ref.digest, ref.iri, ref.kind].join("|");
  return [ref.source, ref.kind, ref.object_id || ref.resource_id, ref.revision, ref.digest, ref.local ? JSON.stringify(ref.local) : ""].join("|");
}

export function sameRef(a?: Ref | null, b?: Ref | null) {
  return Boolean(a && b) && refKey(a) === refKey(b);
}

export function refVersion(ref?: Ref | null) {
  if (!ref) return "";
  return ref.source === "B1" ? String(ref.version || "") : "v" + ref.revision;
}

const b3Kinds: Record<string, string> = { "B3.1": "experiences", "B3.2": "analysis", "B3.3": "reasoning", "B3.4": "decisions", "B3.5": "actions" };

export function refKind(ref: Ref) {
  if (ref.source === "B1") return "ontology";
  if (ref.source === "B2") return ref.kind === "METRIC" ? "metrics" : ref.kind === "RULE" ? "rules" : "terms";
  if (ref.source === "B3") return b3Kinds[ref.kind || ""] || "";
  return "";
}

export function refType(ref: Ref) {
  if (ref.source === "B1") return ref.kind === "CLASS" ? "业务对象" : ref.kind === "OBJECT_PROPERTY" ? "关系" : "属性";
  if (ref.source === "B2") return ref.kind === "METRIC" ? "业务指标" : ref.kind === "RULE" ? "业务规则" : "业务术语";
  if (ref.source === "B3") return "业务知识";
  return "数据资源";
}

export function packageOf(ref: Ref | Package): Package {
  return { domain: ref.domain!, model: ref.model!, version: ref.version!, digest: ref.digest! };
}

export function samePackage(a: Ref | Package, b: Ref | Package) {
  return a.domain === b.domain && a.model === b.model && a.version === b.version && a.digest === b.digest;
}

export function pathKey(path?: FieldPath | null) {
  if (!path) return "";
  if (path.unresolved) return "?" + path.unresolved;
  return [...(path.steps || []).map((s) => refKey(s.relation) + s.direction + refKey(s.target)), refKey(path.field)].join(">");
}

export function fieldPath(field: Ref | undefined, steps: Step[] = []): FieldPath {
  return compact({ steps: steps.length ? steps : undefined, field });
}

export type Namer = (ref: Ref) => string;

export function pathLabel(path: FieldPath | null | undefined, name: Namer) {
  if (!path) return "—";
  if (path.unresolved) return path.unresolved + "（待绑定）";
  const parts = (path.steps || []).map((s) => name(s.target));
  if (path.field) parts.push(name(path.field));
  return parts.join(" › ") || "—";
}

export function collectRefs(value: unknown, out: Ref[] = []): Ref[] {
  if (Array.isArray(value)) value.forEach((item) => collectRefs(item, out));
  else if (value && typeof value === "object") {
    const item = value as Json;
    if (["B1", "B2", "B3"].includes(item.source) && item.digest) out.push(item as Ref);
    else Object.values(item).forEach((child) => collectRefs(child, out));
  }
  return out;
}

// ---------- lifecycle ----------

export interface Target {
  draftId?: string;
  revision?: number;
  base?: Base;
}

export function selector(target: Target): Json {
  if (target.draftId) return { draft_id: target.draftId, expected_draft_revision: target.revision };
  return target.base ? { base: target.base } : {};
}

export function publishBody(spec: Spec, draftId: string, revision: number, confirmation = ""): Json {
  return compact({
    draft_id: draftId,
    expected_draft_revision: revision,
    kind: spec.group === "knowledge" ? spec.code : undefined,
    confirmation,
  });
}

export function queryBody(spec: Spec, domain: string, query = ""): Json {
  return compact({ domain, query: query.trim().slice(0, 160), kind: spec.group === "knowledge" ? spec.code : undefined });
}

export function baseQuery(base: Base) {
  return { v: String(base.revision), lr: String(base.lifecycle_revision), digest: base.digest };
}

export function baseFromQuery(id: string, query: Record<string, unknown>): Base | null {
  const revision = Number(query.v);
  const lifecycle = Number(query.lr);
  if (!Number.isInteger(revision) || revision < 1 || !Number.isInteger(lifecycle) || lifecycle < 1 || typeof query.digest !== "string") return null;
  return { asset_id: id, revision, digest: query.digest, lifecycle_revision: lifecycle };
}

export function can(actions: string[] | undefined, action: string) {
  return Array.isArray(actions) && actions.includes(action);
}

// ---------- terms ----------

export interface TermForm {
  domain: string;
  name: string;
  subject?: Ref;
  name_source?: Json;
  definition: string;
  aliases: string[];
}

export function termCheck(form: TermForm, target: Target): Json {
  return {
    kind: "B2_TERM",
    domain: form.domain,
    subject: form.subject,
    name_source: form.name_source,
    aliases: form.aliases,
    ...(target.draftId ? { draft_id: target.draftId } : selector(target)),
  };
}

export function termSave(form: TermForm, target: Target): Json {
  return { ...termCheck(form, target), ...selector(target), definition: form.definition.trim() };
}

export function nameSourceKey(source?: Json | null) {
  if (!source) return "";
  return source.kind + "|" + refKey(source.target);
}

export const conflictReasons: Record<string, string> = { SAME_NAME: "同域同名", CROSS_DOMAIN_NAME: "跨域同名", ALIAS: "别名重复" };

// ---------- shared conditions ----------

export const opLabels: Record<string, string> = {
  EQ: "=", NE: "≠", LT: "<", LE: "≤", GT: ">", GE: "≥", IN: "属于", CONTAINS: "包含", IS_NULL: "为空", NOT_NULL: "不为空",
};
export const compareOps = ["EQ", "NE", "LT", "LE", "GT", "GE"];
export const typeLabels: Record<string, string> = { string: "文本", integer: "整数", decimal: "小数", date: "日期", dateTime: "日期时间", boolean: "是/否" };

export interface Clause<T> {
  op: "AND" | "OR" | "NOT";
  items: T[];
  kept?: Json;
}

export function emptyClause<T>(): Clause<T> {
  return { op: "AND", items: [] };
}

const junctions = ["AND", "OR", "NOT"];

function readClause<T>(node: Json | undefined, read: (item: Json) => T | null): Clause<T> {
  if (!node) return emptyClause();
  const joined = junctions.includes(node.op);
  const items = (joined ? node.args : [node]).map((item: Json) => (junctions.includes(item.op) ? null : read(item)));
  if (items.some((item: T | null) => item === null)) return { op: "AND", items: [], kept: clone(node) };
  return { op: joined ? node.op : "AND", items };
}

function writeClause<T>(clause: Clause<T>, write: (item: T) => Json): Json | undefined {
  if (clause.kept) return clone(clause.kept);
  const args = clause.items.map(write);
  if (!args.length) return undefined;
  if (clause.op === "NOT") return { op: "NOT", args: args.slice(0, 1) };
  return args.length === 1 ? args[0] : { op: clause.op, args };
}

export function hasClause(clause: Clause<unknown>) {
  return Boolean(clause.kept) || clause.items.length > 0;
}

export function unary(op: string) {
  return op === "IS_NULL" || op === "NOT_NULL";
}

function splitList(text: string) {
  return text.split(/[,，、]/).map((item) => item.trim()).filter(Boolean);
}

// ---------- metrics ----------

export const aggregates = ["SUM", "AVG", "MIN", "MAX", "COUNT", "COUNT_DISTINCT"];
export const mathLabels: Record<string, string> = { ADD: "+", SUB: "−", MUL: "×", DIV: "÷" };
export const modeLabels: Record<string, string> = { FACTS: "基于明细计算", RESULT: "直接读取结果" };
export const mergeLabels: Record<string, string> = { NONE: "仅原粒度", SUM: "可加总量", RATIO: "合并分子分母", WEIGHTED_AVG: "加权平均", DISTINCT: "去重合并" };

export interface Filter {
  field?: FieldPath;
  op: string;
  mode: "value" | "parameter";
  value: string;
  datatype: string;
  quantifier?: string;
  numeric?: boolean;
}

export interface Term {
  id: string;
  op: string;
  field?: FieldPath;
  where: Clause<Filter>;
  extra: Json;
}

export type Piece = { t: "term"; term: Term } | { t: "num"; value: string } | { t: "op"; op: string } | { t: "(" } | { t: ")" };

export interface ResultForm {
  mapping?: Json;
  resource?: Json;
  measure: string;
  dimensions: string[];
  confirmed: boolean;
  grain: string[];
  row_key: string[];
  date_column: string;
  time_role: string;
  batch: string;
  merge: string;
  numerator: string;
  denominator: string;
  fixed: Json;
}

export interface MetricForm {
  name: string;
  domain: string;
  definition: string;
  subject?: Ref;
  output: string;
  unit: string;
  scale: string;
  date_policy: string;
  mode: string;
  pieces: Piece[];
  where: Clause<Filter>;
  dimensions: FieldPath[];
  date_field?: FieldPath;
  mappings: Json[];
  result: ResultForm;
  version?: number;
}

export function emptyResult(): ResultForm {
  return { measure: "", dimensions: [], confirmed: false, grain: [], row_key: [], date_column: "", time_role: "", batch: "", merge: "NONE", numerator: "", denominator: "", fixed: {} };
}

export function emptyMetric(): MetricForm {
  return { name: "", domain: "", definition: "", output: "decimal", unit: "", scale: "2", date_policy: "UNSET", mode: "FACTS", pieces: [], where: emptyClause(), dimensions: [], mappings: [], result: emptyResult(), version: 3 };
}

export function emptyFilter(): Filter {
  return { op: "EQ", mode: "value", value: "", datatype: "" };
}

function readFilter(node: Json): Filter | null {
  const base = { field: clone(node.field), op: node.op, quantifier: node.quantifier };
  const value = node.value;
  if (value && typeof value === "object" && !Array.isArray(value)) {
    if (!value.parameter) return null;
    return { ...base, mode: "parameter", value: value.parameter, datatype: value.datatype };
  }
  const text = Array.isArray(value) ? value.join(", ") : value === undefined ? "" : String(value);
  return { ...base, mode: "value", value: text, datatype: typeof value === "boolean" ? "boolean" : "", ...(typeof value === "number" ? { numeric: true } : {}) };
}

function writeFilter(filter: Filter): Json {
  if (!filter.field) throw new Error("请为筛选条件选择属性。");
  const out: Json = compact({ op: filter.op, field: clone(filter.field), quantifier: filter.quantifier });
  if (unary(filter.op)) return out;
  const text = filter.value.trim();
  if (!text) throw new Error("请填写筛选条件的比较值。");
  if (filter.op === "IN") out.value = splitList(text);
  else if (filter.mode === "parameter") {
    if (!tokenPattern.test(text)) throw new Error("参数名须以字母或数字开头，只含字母、数字和 . _ + -。");
    if (!typeLabels[filter.datatype]) throw new Error("该属性的类型不能作为查询参数。");
    out.value = { parameter: text, datatype: filter.datatype };
  } else if (filter.datatype === "boolean") out.value = text === "true";
  else if (filter.numeric && /^-?[0-9]+$/.test(text)) out.value = Number(text);
  else out.value = text;
  return out;
}

const rank: Record<string, number> = { ADD: 1, SUB: 1, MUL: 2, DIV: 2 };

export function readFormula(node: Json | undefined): Piece[] {
  const out: Piece[] = [];
  const walk = (item: Json) => {
    if (rank[item.op]) {
      const child = (side: Json, right: boolean) => {
        const wrap = rank[side.op] && (rank[side.op] < rank[item.op] || (right && rank[side.op] === rank[item.op]));
        if (wrap) out.push({ t: "(" });
        walk(side);
        if (wrap) out.push({ t: ")" });
      };
      child(item.left, false);
      out.push({ t: "op", op: item.op });
      child(item.right, true);
    } else if (item.op === "NUMBER") out.push({ t: "num", value: item.value });
    else {
      const { id, op, field, where, ...extra } = clone(item);
      out.push({ t: "term", term: { id, op, field, where: readClause(where, readFilter), extra } });
    }
  };
  if (node) walk(node);
  return out;
}

export function writeFormula(pieces: Piece[]): Json | undefined {
  if (!pieces.length) return undefined;
  let at = 0;
  const fail = (): never => {
    throw new Error("计算定义不完整，请检查运算符和括号。");
  };
  const atom = (): Json => {
    const piece = pieces[at++];
    if (!piece) return fail();
    if (piece.t === "(") {
      const inner = sum();
      if (pieces[at++]?.t !== ")") fail();
      return inner;
    }
    if (piece.t === "num") {
      const value = piece.value.trim();
      if (!/^-?(0|[1-9][0-9]{0,29})(\.[0-9]{1,12})?$/.test(value)) throw new Error("请填写有效的常数。");
      return { op: "NUMBER", value };
    }
    if (piece.t !== "term") return fail();
    const term = piece.term;
    if (!term.field) throw new Error(`请为计算项 ${term.id} 选择属性。`);
    return compact({ ...clone(term.extra), op: term.op, id: term.id, field: clone(term.field), where: writeClause(term.where, writeFilter) });
  };
  const chain = (level: number, next: () => Json): Json => {
    let left = next();
    for (;;) {
      const piece = pieces[at];
      if (piece?.t !== "op" || rank[piece.op] !== level) return left;
      at++;
      left = { op: piece.op, left, right: next() };
    }
  };
  const product = () => chain(2, atom);
  const sum = () => chain(1, product);
  const tree = sum();
  if (at !== pieces.length) fail();
  return tree;
}

export function formulaTerms(pieces: Piece[]): Term[] {
  return pieces.flatMap((piece) => (piece.t === "term" ? [piece.term] : []));
}

export function nextTermId(pieces: Piece[]) {
  const used = new Set(formulaTerms(pieces).map((term) => term.id));
  let n = 1;
  while (used.has("m" + n)) n++;
  return "m" + n;
}

export function expectsOperand(pieces: Piece[]) {
  const last = pieces[pieces.length - 1];
  return !last || last.t === "op" || last.t === "(";
}

export function formulaText(node: Json | undefined, name: Namer): string {
  if (!node) return "—";
  if (node.op === "NUMBER") return node.value;
  if (rank[node.op]) {
    const side = (child: Json, right: boolean) => {
      const text = formulaText(child, name);
      return rank[child.op] && (rank[child.op] < rank[node.op] || (right && rank[child.op] === rank[node.op])) ? `(${text})` : text;
    };
    return `${side(node.left, false)} ${mathLabels[node.op]} ${side(node.right, true)}`;
  }
  return `${node.op}(${pathLabel(node.field, name)})`;
}

export function filterText(node: Json | undefined, name: Namer): string {
  if (!node) return "—";
  if (junctions.includes(node.op)) return joinText(node, (item) => filterText(item, name));
  const value = node.value;
  const right = value === undefined ? "" : Array.isArray(value) ? value.join("、") : value?.parameter ? `参数 ${value.parameter}` : typeof value === "object" ? pathLabel(value, name) : String(value);
  return `${pathLabel(node.field, name)} ${opLabels[node.op] || node.op} ${right}`.trim();
}

function joinText(node: Json, show: (item: Json) => string) {
  if (node.op === "NOT") return `NOT (${show(node.args[0])})`;
  return node.args.map((item: Json) => (junctions.includes(item.op) ? `(${show(item)})` : show(item))).join(` ${node.op} `);
}

export function readMetric(form: Json): MetricForm {
  const out = emptyMetric();
  const source = form.source || {};
  Object.assign(out, {
    name: form.name || "", domain: form.domain || "", definition: form.definition || "", subject: clone(form.subject),
    output: form.output || "decimal", unit: form.unit || "", scale: form.scale === undefined ? "" : String(form.scale),
    date_policy: form.date_policy || "UNSET", mode: source.mode || "FACTS", version: form.execution_version ?? (form.source ? undefined : 3),
  });
  if (source.mode === "FACTS") {
    out.pieces = readFormula(source.expression);
    out.where = readClause(source.where, readFilter);
    out.dimensions = clone(source.dimensions || []);
    out.date_field = clone(source.date_field);
    out.mappings = clone(source.mappings || []);
  } else if (source.mode === "RESULT") {
    const s = clone(source);
    out.result = {
      ...emptyResult(), ...s, dimensions: s.dimensions || [], confirmed: Array.isArray(s.dimensions),
      grain: s.grain || [], row_key: s.row_key || [], fixed: s.fixed || {},
    };
  }
  return out;
}

export function writeMetric(form: MetricForm): Json {
  const out: Json = compact({
    kind: "B2_METRIC", execution_version: form.version, name: form.name.trim(), domain: form.domain,
    subject: clone(form.subject), output: form.output, unit: form.unit.trim(), date_policy: form.date_policy,
  });
  out.definition = form.definition.trim();
  if (form.output === "decimal" && String(form.scale).trim() !== "") {
    const scale = Number(form.scale);
    if (!Number.isInteger(scale) || scale < 0 || scale > 12) throw new Error("小数位数须为 0 到 12 的整数。");
    out.scale = scale;
  }
  if (!form.subject) return out;
  if (form.mode === "RESULT") {
    const r = form.result;
    const weighted = r.merge === "RATIO" || r.merge === "WEIGHTED_AVG";
    const dated = form.date_policy === "FIELD";
    out.source = compact({
      mode: "RESULT", resource: clone(r.resource), mapping: clone(r.mapping), measure: r.measure,
      dimensions: r.confirmed ? [...r.dimensions] : undefined, grain: [...r.grain], row_key: [...r.row_key],
      date_column: dated ? r.date_column : "", time_role: dated ? r.time_role.trim() : "", batch: r.batch.trim(),
      fixed: clone(r.fixed), merge: r.merge, numerator: weighted ? r.numerator : "", denominator: weighted ? r.denominator : "",
    });
    return out;
  }
  out.source = compact({
    mode: "FACTS", expression: writeFormula(form.pieces), where: writeClause(form.where, writeFilter),
    dimensions: clone(form.dimensions), date_field: form.date_policy === "FIELD" ? clone(form.date_field) : undefined,
    mappings: clone(form.mappings), missing: "UNKNOWN",
  });
  return out;
}

// ---------- rules ----------

export const constraintLabels: Record<string, string> = { HARD: "必须满足", SOFT: "建议满足" };

export interface RuleInput {
  name: string;
  datatype: string;
  unit?: string;
  scale?: number;
  purpose?: string;
  source_note?: string;
}

export interface Operand {
  source: "METRIC" | "INPUT" | "FIELD" | "VALUE";
  reference?: Ref;
  bindings: Record<string, string>;
  name: string;
  path?: FieldPath;
  value: string;
  datatype: string;
  unit: string;
  scale: number | null;
  extra: Json;
}

export interface Test {
  op: string;
  left: Operand;
  right: Operand;
}

export interface RuleGroup {
  id: string;
  name: string;
  test: Clause<Test>;
  extra: Json;
}

export interface RuleForm {
  name: string;
  domain: string;
  definition: string;
  source_note: string;
  subject?: Ref;
  constraint: string;
  inputs: RuleInput[];
  applies: Clause<Test>;
  groups: RuleGroup[];
  combination: "AND" | "OR" | "NOT";
  keptCombination?: Json;
}

export function operand(source: Operand["source"]): Operand {
  return { source, bindings: {}, name: "", value: "", datatype: "", unit: "", scale: null, extra: {} };
}

export function emptyTest(): Test {
  return { op: "GE", left: operand("METRIC"), right: operand("VALUE") };
}

export function emptyRule(): RuleForm {
  return { name: "", domain: "", definition: "", source_note: "", constraint: "", inputs: [], applies: emptyClause(), groups: [{ id: "C1", name: "", test: emptyClause(), extra: {} }], combination: "AND" };
}

export function nextGroupId(groups: RuleGroup[]) {
  let n = groups.length + 1;
  while (groups.some((g) => g.id === "C" + n)) n++;
  return "C" + n;
}

function readOperand(node: Json): Operand {
  const out = operand(node.source);
  const { source, ...rest } = clone(node);
  if (source === "METRIC") {
    const { reference, bindings, ...extra } = rest;
    return { ...out, reference, bindings: bindings || {}, extra };
  }
  if (source === "INPUT") return { ...out, name: rest.name };
  if (source === "FIELD") {
    const { quantifier, ...path } = rest;
    return { ...out, path, extra: compact({ quantifier }) };
  }
  return { ...out, value: String(rest.value), datatype: rest.datatype, unit: rest.unit || "", scale: rest.scale ?? null };
}

function readTest(node: Json): Test | null {
  if (!compareOps.includes(node.op)) return null;
  return { op: node.op, left: readOperand(node.left), right: readOperand(node.right) };
}

export function fixedDecimal(text: string, scale: number) {
  const match = /^(-?)(0|[1-9][0-9]{0,25})(?:\.([0-9]*))?$/.exec(text.trim());
  if (!match) throw new Error("请填写有效的数值。");
  const fraction = (match[3] || "").replace(/0+$/, "");
  if (fraction.length > scale) throw new Error(`比较值最多保留 ${scale} 位小数。`);
  return match[1] + match[2] + (scale ? "." + fraction.padEnd(scale, "0") : "");
}

function writeOperand(item: Operand): Json {
  if (item.source === "METRIC") {
    if (!item.reference) throw new Error("请为判断条件选择业务指标。");
    return { ...clone(item.extra), source: "METRIC", reference: clone(item.reference), bindings: compact({ ...item.bindings }) };
  }
  if (item.source === "INPUT") {
    if (!item.name) throw new Error("请为判断条件选择规则输入。");
    return { source: "INPUT", name: item.name };
  }
  if (item.source === "FIELD") {
    if (!item.path) throw new Error("请为判断条件选择属性。");
    return { ...clone(item.extra), ...clone(item.path), source: "FIELD" };
  }
  const text = String(item.value).trim();
  if (!item.datatype) throw new Error("请先选择左侧的指标、输入或属性。");
  if (!text) throw new Error("请填写比较值。");
  const out: Json = compact({ source: "VALUE", datatype: item.datatype, unit: item.unit });
  if (item.datatype === "decimal") {
    out.scale = item.scale ?? 0;
    out.value = fixedDecimal(text, out.scale);
  } else if (item.datatype === "integer") {
    if (!/^-?[0-9]+$/.test(text) || !Number.isSafeInteger(Number(text))) throw new Error("请填写整数比较值。");
    out.value = Number(text);
  } else if (item.datatype === "boolean") out.value = text === "true";
  else if (item.datatype === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(text)) throw new Error("请按 YYYY-MM-DD 填写日期。");
  else out.value = text;
  return out;
}

function writeTest(test: Test): Json {
  return { op: test.op, left: writeOperand(test.left), right: writeOperand(test.right) };
}

export function readRule(form: Json): RuleForm {
  const out = emptyRule();
  Object.assign(out, {
    name: form.name || "", domain: form.domain || "", definition: form.definition || "", source_note: form.source_note || "",
    subject: clone(form.subject), constraint: form.constraint || "", inputs: clone(form.inputs || []),
    applies: readClause(form.applies, readTest),
  });
  out.groups = (form.groups || []).map((group: Json) => {
    const { id, name, test, ...extra } = clone(group);
    return { id, name: name || "", test: readClause(test, readTest), extra };
  });
  const combo = form.combination;
  if (combo && combo.op !== "GROUP") {
    const ids = combo.args.map((arg: Json) => (arg.op === "GROUP" ? arg.id : ""));
    if (ids.join() === out.groups.map((g) => g.id).join()) out.combination = combo.op;
    else out.keptCombination = clone(combo);
  }
  return out;
}

function writeInput(input: RuleInput): Json {
  if (!tokenPattern.test(input.name)) throw new Error("输入标识须以字母或数字开头，只含字母、数字和 . _ + -。");
  const numeric = input.datatype === "integer" || input.datatype === "decimal";
  return compact({
    ...clone(input), unit: numeric ? input.unit : undefined,
    scale: input.datatype === "decimal" ? Number(input.scale ?? 0) : undefined,
  });
}

export function writeRule(form: RuleForm): Json {
  const inputs = form.inputs.map(writeInput);
  if (new Set(inputs.map((i) => i.name)).size !== inputs.length) throw new Error("输入标识不能重复。");
  const refs = form.groups.map((g) => ({ op: "GROUP", id: g.id }));
  let combination: Json | undefined = clone(form.keptCombination);
  if (!combination && refs.length) {
    combination = form.combination === "NOT" && refs.length === 1 ? { op: "NOT", args: refs } : refs.length === 1 ? refs[0] : { op: form.combination === "OR" ? "OR" : "AND", args: refs };
  }
  return {
    ...compact({
      kind: "B2_RULE", name: form.name.trim(), domain: form.domain, subject: clone(form.subject), constraint: form.constraint,
      inputs, applies: writeClause(form.applies, writeTest), combination,
      groups: form.groups.map((g) => compact({ ...clone(g.extra), id: g.id, name: g.name.trim(), test: writeClause(g.test, writeTest) })),
    }),
    definition: form.definition.trim(),
    source_note: form.source_note.trim(),
  };
}

export function combinationText(node: Json | undefined): string {
  if (!node) return "—";
  return node.op === "GROUP" ? node.id : joinText(node, combinationText);
}

export interface Slot {
  key: string;
  label: string;
  datatype: string;
  required: boolean;
  hint: string;
  unit?: string;
  scale?: number;
}

const slotLabels: Record<string, string> = { start: "开始日期", end: "结束日期" };

// Required parameters come from the dependency; bindable dimensions from the exact metric version.
export function metricSlots(dep: Json, view?: Json | null): Slot[] {
  const slots: Slot[] = (dep.inputs || []).map((input: Json) => ({
    key: input.name, label: slotLabels[input.name] || input.name, datatype: input.datatype, required: true,
    hint: input.name, unit: input.unit, scale: input.scale,
  }));
  const binding = view?.binding;
  if (!binding?.filters) return slots;
  const dims: unknown[] = view!.form?.source?.dimensions || [];
  for (const key of binding.filters as string[]) {
    const index = Number(key.slice(1));
    const dim = dims[index] as any;
    const type = (view!.fields || []).find((f: Json) => f.path === `source.dimensions.${index}`)?.datatype || "string";
    const hint = typeof dim === "string" ? dim : dim?.field ? shortName(dim.field.iri) : key;
    slots.push({ key, label: binding.labels?.[key] || hint, datatype: type, required: false, hint });
  }
  return slots;
}

export function fitsSlot(input: RuleInput, slot: Slot) {
  return input.datatype === slot.datatype && (input.unit || "") === (slot.unit || "") && (slot.scale === undefined || input.scale === slot.scale);
}

export function inputForSlot(inputs: RuleInput[], slot: Slot): string {
  const base = tokenPattern.test(slot.hint) ? slot.hint : slot.key;
  const same = inputs.find((input) => input.name === base && fitsSlot(input, slot));
  if (same) return same.name;
  let name = base;
  for (let n = 2; inputs.some((input) => input.name === name); n++) name = `${base.slice(0, 60)}_${n}`;
  inputs.push(compact({
    name, datatype: slot.datatype, unit: slot.unit, purpose: slot.label,
    scale: slot.datatype === "decimal" ? slot.scale ?? 2 : undefined,
  }) as RuleInput);
  return name;
}

export function ruleTests(form: RuleForm): Test[] {
  return [...form.applies.items, ...form.groups.flatMap((g) => g.test.items)];
}

export function renameInput(form: RuleForm, from: string, to: string) {
  for (const test of ruleTests(form)) {
    for (const side of [test.left, test.right]) {
      if (side.source === "INPUT" && side.name === from) side.name = to;
      for (const key of Object.keys(side.bindings)) {
        if (side.bindings[key] !== from) continue;
        if (to) side.bindings[key] = to;
        else delete side.bindings[key];
      }
    }
  }
}

// ---------- knowledge ----------

export const sectionLabels: Record<string, string> = {
  background: "使用场景", insights: "实践发现", applicability: "适用条件", limitations: "限制与例外", scenarios: "适用范围与条件",
  questions: "关键问题", evidence_basis: "判断依据", reasoning: "推理过程", conclusions: "结论与解释", factors: "候选方案与准入依据",
  evaluation: "比较方法", principles: "选择原则", situations: "触发情境与条件", objectives: "预期目标", recommendations: "行动建议",
  implementation: "实施要点", constraints: "实施约束", risks: "风险提示", sources: "来源依据", asset: "整体知识",
};

export const sectionPrompts: Record<string, string> = {
  background: "哪些情况会让你想到这条经验？", insights: "写下观察到的信号、有效做法和原因，可用 @ 引用依据。",
  applicability: "哪些前提成立时，这条经验才适用？", limitations: "哪些情形不适用，或不能得出哪些结论？",
  scenarios: "描述触发场景或业务背景。", questions: "写下要回答的具体问题。", evidence_basis: "写下可核实的证据，可用 @ 选择属性、指标和规则。",
  reasoning: "这些证据说明什么？还应排除哪些可能？", conclusions: "区分有证据支持的结论和仍需核实的解释。",
  factors: "说明候选范围和准入要求，可用 @ 引用准入规则。", evaluation: "符合条件的方案如何比较？有哪些取舍？",
  principles: "描述优先原则、冲突处理或需要人工决定的情况。", situations: "描述触发情境，可引用对象属性、指标或规则。",
  objectives: "希望解决什么问题？", recommendations: "描述由谁采取什么行动，必要时引用已有依据。", implementation: "如何跟进、交接或复核？",
  constraints: "写下授权范围、业务前提或禁止事项。", risks: "可能有什么风险，如何防范？", sources: "说明内容来自哪些资料、观察或约定。",
};

export const sectionGroups: Record<string, [string, ...string[]][]> = {
  B31_EXPERIENCE: [["有哪些值得参考的经验？", "insights"], ["适用范围与限制", "background", "applicability", "limitations"], ["来源", "sources"]],
  B33_JUDGMENT: [["需要判断什么？", "questions"], ["依据什么，如何判断？", "evidence_basis", "reasoning"], ["如何解释结论？", "conclusions"], ["适用范围与限制", "scenarios", "limitations"], ["来源", "sources"]],
  B34_DECISION: [["需要作出什么决策？", "questions"], ["哪些方案可以参与比较？", "factors"], ["如何比较和选择？", "evaluation", "principles"], ["适用范围与限制", "scenarios", "limitations"], ["来源", "sources"]],
  B35_ACTION: [["希望达到什么目标？", "objectives"], ["建议谁做什么？", "recommendations", "implementation"], ["需要遵守什么，防范什么？", "constraints", "risks"], ["适用范围与限制", "situations", "limitations"], ["来源", "sources"]],
};

export const necessityLabels: Record<string, string> = { REQUIRED: "必须使用", CONDITIONAL: "条件使用", OPTIONAL: "仅供参考" };

export function sectionsOf(code: string) {
  return (sectionGroups[code] || []).flatMap((group) => group.slice(1));
}

export function allowedSources(position: string): string[] {
  if (position === "sources") return ["B3"];
  if (position === "background") return ["B1", "METRIC"];
  if (["questions", "objectives", "applicability", "constraints", "limitations", "scenarios", "situations"].includes(position)) return ["B1", "METRIC", "RULE"];
  return ["B1", "METRIC", "RULE", "B3"];
}

export interface Segment {
  text?: string;
  ref_id?: string;
}

export interface KnowledgeForm {
  kind: string;
  name: string;
  domain: string;
  definition: string;
  summary: string;
  aliases: string[];
  sections: Record<string, Segment[][]>;
  references: Json[];
  saved: string[];
}

export function emptyKnowledge(kind: string): KnowledgeForm {
  return { kind, name: "", domain: "", definition: "", summary: "", aliases: [], sections: Object.fromEntries(sectionsOf(kind).map((k) => [k, [[{ text: "" }]]])), references: [], saved: [] };
}

// Keeps one editable text slot around every reference.
export function normalize(segments: Segment[]): Segment[] {
  const out: Segment[] = [{ text: "" }];
  for (const seg of segments) {
    if (seg.ref_id) out.push({ ref_id: seg.ref_id }, { text: "" });
    else out[out.length - 1].text += seg.text || "";
  }
  return out;
}

export function readKnowledge(view: Json): KnowledgeForm {
  const out = emptyKnowledge(view.kind);
  const content = view.content || view.professional || {};
  Object.assign(out, { name: view.name || "", domain: view.domain || "", definition: content.definition || "", summary: content.summary || "", aliases: [...(content.aliases || [])] });
  for (const key of sectionsOf(view.kind)) {
    const rows: Segment[][] = view.content
      ? (content.sections?.[key] || []).map((p: Json) => normalize(p.segments))
      : (content[key] || []).map((text: string) => [{ text }]);
    if (rows.length) out.sections[key] = rows;
  }
  out.references = clone(view.references || []);
  out.saved = out.references.map((r) => r.ref_id);
  return out;
}

export function insertRef(form: KnowledgeForm, position: string, paragraph: number, index: number, offset: number, target: Ref, drop = 0) {
  let n = form.references.length + 1;
  const used = new Set([...form.saved, ...form.references.map((r) => r.ref_id)]);
  while (used.has("r" + n)) n++;
  const id = "r" + n;
  const segments = form.sections[position][paragraph];
  const text = segments[index].text || "";
  segments.splice(index, 1, { text: text.slice(0, Math.max(0, offset - drop)) }, { ref_id: id }, { text: text.slice(offset) });
  form.references.push({ ref_id: id, position, target: clone(target), purpose: sectionLabels[position] || "引用", necessity: "REQUIRED", mode: "EXACT", selection: "EXPLICIT", usage: "KNOWLEDGE" });
  return id;
}

export function removeRef(form: KnowledgeForm, id: string) {
  form.references = form.references.filter((r) => r.ref_id !== id);
  for (const key of Object.keys(form.sections)) {
    form.sections[key] = form.sections[key].map((p) => normalize(p.filter((s) => s.ref_id !== id)));
  }
}

export function writeKnowledge(form: KnowledgeForm): Json {
  const sections: Json = {};
  for (const [key, rows] of Object.entries(form.sections)) {
    const paragraphs = rows
      .map((p) => p.filter((s) => s.ref_id || s.text).map((s) => (s.ref_id ? { ref_id: s.ref_id } : { text: s.text! })))
      .filter((p) => p.some((s) => s.ref_id || s.text?.trim()))
      .map((segments) => ({ segments }));
    if (paragraphs.some((p) => p.segments.some((s) => /[⟦⟧]/.test(s.text || "")))) throw new Error("正文不能包含 ⟦ 或 ⟧ 字符。");
    if (paragraphs.length) sections[key] = paragraphs;
  }
  const references = form.references.map((r) => {
    if (r.redacted) return clone(r);
    if (!String(r.purpose || "").trim()) throw new Error("请填写引用用途。");
    const out: Json = { ...clone(r), purpose: r.purpose.trim() };
    if (out.necessity === "CONDITIONAL") {
      if (!String(out.condition || "").trim()) throw new Error("请填写条件使用的适用条件。");
    } else {
      delete out.condition;
      delete out.basis;
    }
    return out;
  });
  return { kind: form.kind, name: form.name.trim(), domain: form.domain, content: { definition: form.definition.trim(), summary: form.summary.trim(), aliases: [...form.aliases], sections }, references };
}

export function knowledgeSave(form: KnowledgeForm, target: Target): Json {
  const body = { ...writeKnowledge(form), ...selector(target) };
  const kept = new Set(form.references.map((r) => r.ref_id));
  return { ...body, removed_ref_ids: form.saved.filter((id) => !kept.has(id)) };
}

// ---------- issues ----------

const issueText: Record<string, string> = {
  REQUIRED: "发布前请补齐", REQUIRED_FOR_ACTIVATION: "发布前请补齐", CONFIRM_DATE: "请确认统计日期选择",
  CONFIRM_DIMENSIONS: "请确认可分析维度", BINDING_REQUIRED: "缺少可用的数据映射或执行绑定，请确认已选择一个已发布映射且所用属性均已映射",
  UNSUPPORTED_CALCULATION: "当前计算定义无法执行，请检查小数位数和计算方式", INVALID_DEFINITION: "定义不符合发布要求",
  UNRESOLVED_REFERENCE: "引用不可用或已失效", TYPE_MISMATCH: "比较值或字段类型不匹配", UNIT_MISMATCH: "单位不一致",
  TYPE_OR_UNIT_MISMATCH: "两侧类型或单位不一致", SCALE_MISMATCH: "两侧小数位数不一致", INVALID_BINDING: "输入绑定不完整或类型不一致",
  UNUSED_INPUT: "该输入未被使用", INPUT_REQUIRED: "引用的输入不存在", SUBJECT_BINDING_REQUIRED: "所引用资产的业务对象与当前对象不一致",
  METRIC_TYPE_REQUIRED: "指标缺少可执行的数值类型", INVALID_OPERATOR: "该类型不支持此比较符", ZERO_DIVISOR: "除数不能为 0",
  MEASURE_REQUIRED: "至少需要一个计算项", DUPLICATE_DIMENSION: "维度重复", DUPLICATE_TERM: "计算项标识重复",
  INTEGER_SCALE: "整数输出不能设置小数位", INVALID_COLUMNS: "字段重复或与度量字段冲突", CONTRIBUTIONS_REQUIRED: "请选择不同的分子和分母字段",
  PARAMETER_CONFLICT: "参数名冲突", INCOMPLETE_DEFINITION: "正文不满足发布要求", GROUP_MISMATCH: "条件组合与条件不一致",
  STALE: "所引用的版本已变化", RESTRICTED: "部分引用无权查看", REVIEW_REQUIRED: "历史定义需要重新编制",
  MULTIPLE_CARDINALITY: "多值属性不能直接使用", UNKNOWN_CARDINALITY: "属性基数未知", DATE_REQUIRED: "请选择日期属性",
  FILTER_SCOPE: "跨对象筛选需要限定范围", INVALID_REQUEST: "内容格式不正确", DUPLICATE_ALIAS: "别名重复", INVALID_TEXT: "文本包含不允许的内容",
};

const pathText: Record<string, string> = {
  subject: "业务对象", unit: "单位", scale: "小数位数", source: "指标值来源", date_policy: "统计日期", expression: "计算定义",
  where: "筛选条件", dimensions: "可分析维度", date_field: "统计日期", mappings: "数据映射", mapping: "数据映射", resource: "结果来源",
  measure: "度量字段", row_key: "行键", grain: "结果粒度", batch: "结果批次", date_column: "日期字段", time_role: "时间角色",
  merge: "合并策略", constraint: "约束强度", inputs: "规则输入", applies: "适用范围", groups: "判断条件", test: "判断表达式",
  combination: "条件组合", bindings: "输入绑定", definition: "定义", references: "引用", name_source: "名称来源", aliases: "别名",
  form: "整份内容", content: "正文", left: "左侧", right: "右侧", value: "比较值", field: "属性",
};

export function issuePath(path: string) {
  const parts = path.split(".");
  const out: string[] = [];
  parts.forEach((part, i) => {
    if ((part === "source" || part === "content" || part === "sections") && i < parts.length - 1) return;
    if (/^\d+$/.test(part)) out[out.length - 1] = (out[out.length - 1] || "") + " " + (Number(part) + 1);
    else if (part !== "args") out.push(sectionLabels[part] || pathText[part] || part);
  });
  return out.join(" · ");
}

export function issueLine(issue: Issue) {
  return `${issuePath(issue.path)}：${issueText[issue.code] || issue.message || issue.code}`;
}

// ---------- legacy V0.14.0 experience drafts, used when the professional workbench is off ----------
const domainToken = /^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/;

export interface ExperienceBody {
  definition: string;
  summary: string;
  aliases: string[];
  background: unknown[];
  insights: unknown[];
  applicability: unknown[];
  limitations: unknown[];
  sources: unknown[];
}

export function experienceBody(definition: string, aliases: string[]): ExperienceBody {
  return {
    definition: definition.trim(),
    summary: "",
    aliases: aliases.map((item) => item.trim()).filter(Boolean).slice(0, 12),
    background: [],
    insights: [],
    applicability: [],
    limitations: [],
    sources: [],
  };
}

export function experienceCreate(name: string, domainId: string, definition: string, aliases: string[]) {
  if (!domainToken.test(domainId)) return null;
  const body: Record<string, unknown> = { name: name.trim(), domain_id: domainId, kind: "B31_EXPERIENCE" };
  if (definition.trim() || aliases.some((item) => item.trim())) body.content = experienceBody(definition, aliases);
  return body;
}

export function experienceSave(draftId: string, revision: number, name: string, domainId: string, definition: string, aliases: string[]) {
  if (!domainToken.test(domainId)) return null;
  return {
    draft_id: draftId,
    expected_draft_revision: revision,
    name: name.trim(),
    domain_id: domainId,
    kind: "B31_EXPERIENCE",
    content: experienceBody(definition, aliases),
    references: [],
  };
}

export function legacyPublishBody(draftId: string, revision: number) {
  return { draft_id: draftId, expected_draft_revision: revision };
}

export const experienceDomainNotice = "业务经验的业务域须使用工作台域标识，当前选择不能提交。";

export interface RuleContext {
  form: RuleForm;
  deps: Record<string, Json[]>;
  slots: Record<string, Slot[]>;
  load: (ref: Ref) => void;
}

export const ruleTypes = ["string", "integer", "decimal", "date", "boolean"];
