import type { ServiceResult } from "./types";

const replenishmentColumns = ["物料", "需求量", "当前可用", "原始缺口"];
const amount = (value: unknown): boolean =>
  (typeof value === "string" || typeof value === "number") && /^\d+(?:\.\d+)?$/.test(String(value));

export function replenishmentAnswer(message: {
  role?: "user" | "assistant";
  content_redacted?: boolean;
  result?: ServiceResult | null;
}) {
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
  };
}
