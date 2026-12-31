import { APIError, formatError } from "./api";

type Obj = Record<string, any>;
const obj = (v: unknown): Obj => (v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {});
const list = (v: unknown): any[] => (Array.isArray(v) ? v : []);
const str = (v: unknown) => (typeof v === "string" ? v.trim() : "");
const own = <T>(table: Record<string, T>, key: unknown): T | undefined =>
  typeof key === "string" && Object.prototype.hasOwnProperty.call(table, key) ? table[key] : undefined;

export interface ChatMessage {
  id: string;
  role: string;
  content: string;
  answer?: { kind?: string; include_tool_table?: boolean };
  execution_id?: string;
  execution_ids?: string[];
  result?: unknown;
  content_redacted?: boolean;
  tool_outcomes?: { kind: string; status: string; execution_id?: string }[];
}

export function readMessage(raw: unknown): ChatMessage {
  const m = obj(raw);
  const base = { id: str(m.id), role: str(m.role) || "assistant", content: typeof m.content === "string" ? m.content : "" };
  if (m.content_redacted === true) return { ...base, content_redacted: true };
  return {
    ...base,
    answer: m.answer ? obj(m.answer) : undefined,
    execution_id: str(m.execution_id),
    execution_ids: list(m.execution_ids).map(str).filter(Boolean),
    result: m.result ?? undefined,
    tool_outcomes: list(m.tool_outcomes).map(obj).map((o) => ({ kind: str(o.kind), status: str(o.status), execution_id: str(o.execution_id) })),
  };
}

export function readHistory(raw: unknown) {
  const page = obj(raw);
  return { messages: list(page.data).map(readMessage), before: page.has_more === true ? str(page.next_before_message_id) : "" };
}

/** Returns the completed answer only when the stream carries a matching done event. */
export function readAnswer(stream: string): ChatMessage | null {
  let answer: ChatMessage | null = null;
  let done = "";
  for (const block of stream.replace(/\r\n/g, "\n").split("\n\n")) {
    let event = "";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (!data.length) continue;
    let body: Obj;
    try {
      body = obj(JSON.parse(data.join("\n")));
    } catch {
      continue;
    }
    if (event === "answer") answer = readMessage(body);
    if (event === "done" && body.done === true) done = str(body.message_id);
  }
  return answer && answer.id && answer.id === done ? answer : null;
}

export type Tone = "ok" | "neutral" | "warn" | "bad";
export interface Status { label: string; detail: string; tone: Tone }

const statuses: Record<string, Status> = {
  SUCCESS: { label: "已完成", detail: "", tone: "ok" },
  EMPTY: { label: "查无结果", detail: "查询已完成，本次范围内没有符合条件的数据。", tone: "neutral" },
  PARTIAL: { label: "结果不完整", detail: "只取得了部分结果，不能当作全部。", tone: "warn" },
  FAILED: { label: "执行失败", detail: "执行未成功，没有形成业务结论。", tone: "bad" },
  NO_MATCH: { label: "未找到", detail: "在当前可见范围内没有找到匹配的内容。", tone: "neutral" },
  DENIED: { label: "无权访问", detail: "当前用户或应用没有这项权限，不能据此判断有没有数据。", tone: "bad" },
  UNAVAILABLE: { label: "不可用", detail: "所需内容不存在、版本已变化或当前不可访问。", tone: "warn" },
  NOT_READY: { label: "暂不可执行", detail: "这项能力尚未具备执行条件，本次没有执行。", tone: "warn" },
  CONFLICT: { label: "条件冲突", detail: "版本、分页依据或数据覆盖证明不满足要求，本次没有执行。", tone: "warn" },
  REJECTED: { label: "请求被拒绝", detail: "请求参数不符合要求，本次没有执行。", tone: "warn" },
  FAILURE: { label: "服务故障", detail: "服务暂时不可用，没有取得结果。", tone: "bad" },
  TIMEOUT: { label: "执行超时", detail: "执行超时，没有形成业务结论。", tone: "bad" },
};
const unknownStatus: Status = { label: "状态未知", detail: "无法识别这次执行的状态。", tone: "warn" };
export const statusOf = (code: unknown) => own(statuses, code) || unknownStatus;

const kinds: Record<string, string> = { DISCOVERY: "查找内容", CONTEXT: "读取说明", EXECUTION: "业务执行", SERVICE: "业务服务" };

export function chatFailure(error: unknown): Status {
  if (!(error instanceof APIError)) return { label: "连接中断", detail: "没有收到完整答复，执行状态需要核实。", tone: "bad" };
  let code = "FAILURE";
  if (error.status === 401 || error.status === 403 || error.code === "AUTHORIZATION_DENIED") code = "DENIED";
  else if (error.code === "EXECUTION_TIMEOUT" || error.status === 504) code = "TIMEOUT";
  else if (error.code === "REFERENCE_NOT_READY") code = "NOT_READY";
  else if (error.status === 404 || error.code === "ASSET_UNAVAILABLE") code = "UNAVAILABLE";
  else if (error.status === 409) code = "CONFLICT";
  else if (error.status < 500 && error.status !== 429) code = "REJECTED";
  return { ...statusOf(code), detail: formatError(error) };
}

export function recoveryNotice(state: unknown) {
  return own<string>({
    COMPLETED: "已找回上次执行的结果。",
    FAILED: "上次执行被拒绝，没有形成业务结论。",
    ABANDONED_BEFORE_EXECUTION: "上次提问在执行前中断，可以重新提问。",
    NO_PENDING_RECOVERY: "没有待核实的执行。",
    TOOL_EXECUTION_STATUS: "上次执行的状态仍未确认，请稍后再核实。为避免重复执行，系统不会自动重发。",
  }, state) || "上次执行的状态仍未确认，请稍后再核实。";
}

export interface Table { columns: string[]; rows: string[][] }

function cell(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "是" : "否";
  if (typeof v === "string" || typeof v === "number") return String(v);
  return Array.isArray(v) && v.every((x) => typeof x !== "object") ? v.map(cell).join("、") : "—";
}

function table(columns: unknown, rows: unknown): Table | null {
  const names = list(columns).map((c) => str(c) || str(obj(c).name));
  const data = list(rows);
  if (!names.length || names.some((n) => !n) || !data.length) return null;
  const body: string[][] = [];
  for (const row of data) {
    if (Array.isArray(row) && row.length === names.length) body.push(row.map(cell));
    else if (row && typeof row === "object" && !Array.isArray(row)) body.push(names.map((n) => cell(row[n])));
    else return null;
  }
  return { columns: names, rows: body };
}

const conclusions: Record<string, Status> = {
  SATISFIED: { label: "满足", detail: "按正式规则判定为满足。", tone: "ok" },
  UNSATISFIED: { label: "不满足", detail: "按正式规则判定为不满足。", tone: "bad" },
  UNKNOWN: { label: "无法判定", detail: "现有数据不足以得出结论，不能视为不满足或没有数据。", tone: "warn" },
  NOT_APPLICABLE: { label: "不适用", detail: "本次情形不在该规则的适用范围内。", tone: "neutral" },
};
const unknownValue = (reason: unknown): Status => ({
  label: "结果未知",
  detail: reason === "ZERO_DIVISOR" ? "计算的分母为零，无法得出数值。" : "缺少必要数据，无法得出数值，不能视为 0。",
  tone: "warn",
});

export interface ResultView {
  status: Status;
  value: string;
  table: Table | null;
  /** Service tables stay folded unless the answer asked to show them. */
  folded: boolean;
  notes: string[];
}

const columnLabels: Record<string, string> = { subject: "对象", count: "数量" };
const columnLabel = (name: string) => own(columnLabels, name) || name.replace(/^related_(\d)$/, "关联对象 $1");

export function resultView(message: ChatMessage): ResultView | null {
  const envelope = obj(message.result);
  if (!str(envelope.status)) return null;
  const view: ResultView = { status: statusOf(envelope.status), value: "", table: null, folded: false, notes: [] };
  if (envelope.status === "FAILED") return view;
  const r = obj(envelope.result);
  const unit = str(r.unit) ? " " + str(r.unit) : "";
  const conclusion = own(conclusions, r.outcome);
  const c2 = obj(r.c2);
  const page = obj(c2.page);
  const rows = list(r.rows);
  if (conclusion) {
    if (envelope.status === "SUCCESS") view.status = conclusion;
    else view.notes.push(`规则判定：${conclusion.label}。${conclusion.detail}`);
  } else if (rows.length && rows.every((row) => obj(row).dimensions && "value" in obj(row))) {
    const keys = Object.keys(obj(rows[0].dimensions));
    view.table = {
      columns: [...keys.map((_, i) => (keys.length > 1 ? `分组 ${i + 1}` : "分组")), "结果"],
      rows: rows.map((row) => [...keys.map((k) => cell(obj(row.dimensions)[k])), row.value == null ? "未知" : cell(row.value) + unit]),
    };
    if (rows.some((row) => row.value == null)) view.notes.push("标为“未知”的分组缺少必要数据或无法计算，不能视为 0。");
  } else if ("value" in r && !rows.length && !r.detail && ("reason" in r || unit)) {
    if (r.value == null) {
      if (str(r.reason)) view.status = unknownValue(r.reason);
    } else if (typeof r.value === "string" || typeof r.value === "number") view.value = cell(r.value) + unit;
  } else {
    view.table = table(r.columns, r.rows);
    if (view.table && str(r.type).toUpperCase() === "TABLE") view.folded = message.answer?.include_tool_table !== true;
  }
  if (page.query_version === 2) {
    const limited = page.coverage !== "COMPLETE";
    const noun = page.grain === "PATH" ? "条关联明细" : "个对象";
    const total = Number.isInteger(page.total) ? page.total : null;
    const counted = view.table?.columns.length === 1 && view.table.columns[0] === "count";
    if (view.table) view.table.columns = view.table.columns.map(columnLabel);
    if (counted && total !== null) {
      view.table = null;
      view.value = `${limited ? "可见范围内" : "共"} ${total} ${noun}`;
      if (total === 0) view.status = statusOf("EMPTY");
    } else if (total !== null && total > 0) {
      view.notes.push(`本页 ${rows.length} 条，${limited ? "可见范围内" : ""}共 ${total} ${noun}。`);
    }
    if (c2.has_more === true) view.status = { label: "还有后续结果", detail: "本页不是全部结果。", tone: "warn" };
    if (limited) {
      view.notes.push("仅覆盖当前授权可见的范围，不能代表全部数据。");
      if (view.status === statuses.EMPTY) view.status = { label: "可见范围内无结果", detail: "当前授权可见的范围内没有符合条件的数据，不能推断范围之外也没有。", tone: "warn" };
    }
  } else if (c2.has_more === true || r.truncated === true) {
    view.notes.push("还有未返回的结果。");
  }
  return view;
}

export interface ExecutionRow { key: string; title: string; executionId: string; status: Status | null; result: ResultView | null }

export function executionRows(message: ChatMessage): ExecutionRow[] {
  if (message.role !== "assistant" || message.content_redacted) return [];
  const outcomes = message.tool_outcomes || [];
  const ids = [...new Set([...(message.execution_ids || []), message.execution_id || ""].filter(Boolean))];
  const primary = message.execution_id || ids[0] || "";
  const result = resultView(message);
  const executed = ids.length > 0 || outcomes.some((o) => o.kind === "EXECUTION" || o.kind === "SERVICE");
  const rows: ExecutionRow[] = [];
  const seen = new Set<string>();
  const add = (id: string, kind: string, status: string) => {
    if (seen.has(id)) return;
    seen.add(id);
    const shown = id === primary ? result : null;
    rows.push({ key: id, title: own(kinds, kind) || "业务执行", executionId: id, status: shown?.status || (status ? statusOf(status) : null), result: shown });
  };
  outcomes.forEach((o, i) => {
    if (o.execution_id && ids.includes(o.execution_id)) add(o.execution_id, o.kind, o.status);
    // An empty search before a later execution is only an intermediate attempt.
    else if (!(o.status === "NO_MATCH" && executed)) {
      rows.push({ key: "o" + i, title: own(kinds, o.kind) || "受控调用", executionId: "", status: statusOf(o.status), result: null });
    }
  });
  ids.forEach((id) => add(id, "", ""));
  if (!primary && result) rows.push({ key: "result", title: "业务执行", executionId: "", status: result.status, result });
  return rows;
}

export interface EvidenceView {
  status: Status;
  tables: { title: string; summary: string; table: Table | null }[];
  flow: { title: string; what: string; why: string; result: string; sources: string[] }[];
  sources: string[];
  formula: string;
  limits: string[];
  versions: string[];
  redacted: boolean;
}

const sourceNames: Record<string, string> = {
  GOVERNED_C2: "受权业务数据",
  GOVERNED_SYNTHETIC_C2: "受权业务数据（含合成验收数据）",
  EXPLICIT_REQUEST_INPUT: "本地验证数据",
  "Onto-SupplyChain synthetic seed": "供应链合成验证数据",
};
const dependencyNames: Record<string, string> = { ASSET: "业务资产", MAPPING: "数据映射", RESOURCE: "数据资源", RUNTIME_CONFIG: "运行配置" };
const extraTables: Record<string, string> = { net_gap: "净缺口", work_center_load: "工作中心负荷", atp_plan_comparison: "交付方案比较" };
const texts = (v: unknown) => list(v).map(str).filter(Boolean);
const day = (v: unknown) => (/^\d{4}-\d{2}-\d{2}/.test(str(v)) ? str(v) : "");
const sourceLine = (name: string, asOf: unknown) => (day(asOf) ? `${name}（业务时点 ${day(asOf)}）` : name);

/** Projects only business-facing fields. Returns null when the evidence belongs to another execution. */
export function evidenceView(raw: unknown, executionId: string): EvidenceView | null {
  const e = obj(raw);
  if (!executionId || e.execution_id !== executionId) return null;
  const b = obj(e.business_evidence);
  const business = b.contract === "de.business-evidence/1.0" && b.execution_id === executionId && b.status === e.status ? b : {};
  const basis = obj(e.calculation_basis);
  const tables: EvidenceView["tables"] = [];
  if (e.status === "SUCCESS") {
    for (const [key, value] of Object.entries(business)) {
      const t = obj(value);
      const parsed = t.type === "table" ? table(t.columns, t.rows) : null;
      const summary = str(t.summary);
      if (parsed || (summary && own(extraTables, key))) {
        tables.push({ title: key === "answer" ? "执行结果" : own(extraTables, key) || "补充结果", summary, table: parsed });
      }
    }
  }
  const flow = list(business.flow).map(obj).map((s) => ({
    title: str(s.business_step) || "业务处理",
    what: str(s.what), why: str(s.why), result: str(s.result),
    sources: list(s.data_sources).map(obj).filter((d) => str(d.name)).map((d) => sourceLine(str(d.name), d.as_of)),
  }));
  const sources = list(e.source_references).map(obj).flatMap((s) => {
    const known = own(sourceNames, s.source);
    if (!known) return [];
    const name = /[\u4e00-\u9fa5]/.test(str(s.package)) ? str(s.package) : known;
    return [sourceLine(name + (str(s.order) ? " · " + str(s.order) : ""), s.as_of)];
  });
  return {
    status: statusOf(e.status),
    tables, flow,
    sources: [...new Set(sources)],
    formula: flow.length ? "" : str(basis.formula),
    limits: [...new Set([...texts(obj(business.basis).limits), ...texts(basis.limitations)])],
    versions: [...new Set(list(e.actual_dependencies).map(obj).filter((d) => str(d.version)).map((d) => `${own(dependencyNames, d.type) || "依赖"} ${str(d.version)}`))],
    redacted: list(e.redactions).length > 0,
  };
}
