import type { replenishmentAnswer } from "./replenishmentAnswer";

type ClipboardMessage = {
  content: string;
  result?: {
    result?: {
      columns?: { name: string }[];
      rows?: unknown[][];
    } | null;
  } | null;
};

function clipboardCell(value: unknown): string {
  return String(value ?? "")
    .replace(/\r?\n/g, " ")
    .replace(/\t/g, " ");
}

export function messageClipboardText(message: ClipboardMessage, structured?: ReturnType<typeof replenishmentAnswer>): string {
  const table = message.result?.result;
  const columns = table?.columns ?? [];
  const rows = table?.rows ?? [];
  if (!columns.length || !rows.length) return message.content;

  return [
    ...(structured ? ["结论", structured.conclusion, ...(structured.basis ? [structured.basis] : [])] : [message.content.trim()]),
    "",
    "结果表",
    columns.map((column) => clipboardCell(column.name)).join("\t"),
    ...rows.map((row) => row.map(clipboardCell).join("\t")),
    ...(structured ? ["", "口径与限制", structured.limitation] : []),
    ...(structured?.contextNote ? ["", "上下文范围", structured.contextNote] : []),
  ].join("\n");
}
