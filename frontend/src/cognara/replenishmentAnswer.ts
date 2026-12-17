import type { ContextSummary, ServiceResult } from "./types";

const replenishmentColumns = ["物料", "需求量", "当前可用", "原始缺口"];
const amount = (value: unknown): boolean =>
  (typeof value === "string" || typeof value === "number") && /^\d+(?:\.\d+)?$/.test(String(value));

const hardMetaQuestion = /什么意思|解释|为什么|怎么算|怎么来的|口径|来源|依据|限制|说明|含义|可信|靠谱|复核|如何理解/;
const contextQuestion = /上下文/;
const calculationQuestion = /多少|计算|重算|再算|算一下|算一次|查一下|核对|缺口|物料|需求|数量|订单|插单|延迟|上调|下调|改成|改为|增加到|提高到/;

/**
 * Ask about the previous answer rather than requesting a new gap calculation.
 * These follow-ups must show the model's explanatory text instead of
 * replacing it with another copy of the replenishment service result.
 */
export function isMetaFollowUp(question?: string): boolean {
  const text = (question ?? "").trim();
  if (!text) return false;
  if (hardMetaQuestion.test(text)) return true;
  return contextQuestion.test(text) && !calculationQuestion.test(text);
}

function contextNote(content?: string): string {
  return (content ?? "")
    .split(/\r?\n\s*\r?\n/)
    .map((paragraph) => paragraph.trim())
    .filter(Boolean)
    .filter((paragraph) =>
      /完整性|缺失|内容类别|未随[^。\n]*提供|资产上下文[^。\n]*限制|部分可见|并未返回[^。\n]*内容|更深层/.test(paragraph),
    )
    .join("\n\n");
}

const contextFamilyLabels: Record<string, string> = {
  B1: "业务语义模型",
  B2: "业务运营资产",
  B3: "业务推理与行动资产",
  C1: "数据资源",
};

function structuredContextNote(summaries?: ContextSummary[]): string {
  if (!summaries?.length) return "";
  const notes = summaries.map((summary) => {
    const families = (values?: string[]) =>
      (values ?? []).map((value) => contextFamilyLabels[value] ?? "其他业务内容类别");
    const parts: string[] = [];
    const present = families(summary.content_families);
    const missing = families(summary.missing_content_families);
    if (present.length) parts.push(`已提供：${present.join("、")}`);
    if (missing.length) parts.push(`未随上下文提供：${missing.join("、")}`);
    if (summary.completeness?.toUpperCase() === "COMPLETE" && !missing.length) {
      parts.push("内容类别完整");
    } else if (summary.completeness?.toUpperCase() === "LIMITED") {
      parts.push("上下文范围为有限内容");
    }
    if ((summary.limits ?? []).includes("LOCAL_STRUCTURE")) {
      parts.push("模型结构仅部分可见");
    }
    if (summary.truncated) parts.push("上下文已按预算截断");
    if (!parts.length) return "";
    return `本次资产上下文范围：${parts.join("；")}。回答仅依据已返回内容，未对缺失内容作补写。`;
  }).filter(Boolean);
  return [...new Set(notes)].join("\n\n");
}

export function replenishmentAnswer(message: {
  role?: "user" | "assistant";
  content?: string;
  content_redacted?: boolean;
  result?: ServiceResult | null;
  context_summaries?: ContextSummary[];
}, question?: string) {
  if (isMetaFollowUp(question)) return null;
  const response = message.result;
  const table = response?.result;
  if (message.role !== "assistant" || message.content_redacted || response?.status !== "SUCCESS"
      || response.service_ref?.service_id !== "replenishment-gap" || table?.type !== "TABLE"
      || !Array.isArray(table.columns) || table.columns.length !== replenishmentColumns.length
      || !table.columns.every((column, i) => column?.name === replenishmentColumns[i])
      || !Array.isArray(table.rows) || !table.rows.length
      || !table.rows.every(row => Array.isArray(row) && row.length === 4
        && typeof row[0] === "string" && row[0].trim() && row.slice(1).every(amount))) return null;

  const shortages = table.rows.filter(row => /[1-9]/.test(String(row[3]))).length;
  return {
    conclusion: shortages === 0
      ? `已核对 ${table.rows.length} 种物料，均无原始缺口。`
      : `已核对 ${table.rows.length} 种物料，其中 ${shortages} 种有原始缺口。`,
    basis: typeof table.summary === "string" ? table.summary.trim() : "",
    limitation: "原始缺口未计入替代料、后续到货或采购取整，不等于下单数量，也不构成交期承诺。",
    contextNote: structuredContextNote(message.context_summaries) || contextNote(message.content),
  };
}
